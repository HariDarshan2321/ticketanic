"""Learning from solved cases: a case closed by people can propose a NEW knowledge entry.

The draft is only a suggestion. It joins the same pending queue as KB fixes and goes live only
after a named approver, like every other knowledge change.
"""

import hashlib
import logging
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.agent import learn
from app.agent.kb_store import KBStore, latest_approved
from app.contracts import Case, CaseEvent, Evidence, KBFix, KBRevision
from app.engine.cases import ENGINE, fold, history
from app.engine.mask import mask_text
from app.engine.store import Store
from app.extract.gemini import GeminiClient
from app.loader.hierarchy import get_hierarchy

log = logging.getLogger(__name__)

SEEN = "kb_add_cases"
CASE_SOURCE = "case_events"
NO_ENTRY_YET = "No entry yet."
CLOSED_SQL = (
    "SELECT case_id, max(ts) AS t FROM case_events WHERE type = 'closed' "
    "GROUP BY case_id ORDER BY t"
)


class KBAddDraft(BaseModel):
    worth_adding: bool = Field(
        description="True only if the case taught something new and reusable for this place."
    )
    title: str = Field(description="Short entry title, e.g. 'Studio 11: door keypad'.")
    body: str = Field(description="Entry in Markdown, plain sentences, same style as the others.")
    scope: Literal["unit", "building"] = Field(
        description="unit if it is about this flat only; building if every flat there is affected."
    )
    reason: str = Field(description="One sentence for the reviewer: why future cases need this.")
    used: list[str] = Field(description="Ids of the case notes the entry is based on.")


def entry_id_for(case_id: str) -> str:
    return "kne-" + hashlib.sha256(f"kb-add:{case_id}".encode()).hexdigest()[:12]


def _notes(case: Case) -> dict[str, str]:
    """What people on the case said or did, by note id. Guest words are never notes."""
    steps = {s.id: s.text for s in case.steps}
    notes: dict[str, str] = {}
    for e in case.history:
        text = _note(e, steps)
        if text:
            notes[f"{e.case_id}#{e.seq}"] = text
    return notes


def _note(e: CaseEvent, steps: dict[str, str]) -> str | None:
    field = e.data.get("field")
    if isinstance(field, dict) and (field.get("text") or "").strip():
        said = str(field["text"]).strip()
        if field.get("kind") == "voice" or len(said) > 3:
            return f"{e.actor} reported from the flat: {said}"
    if e.type == "step_done":
        done = "; ".join(steps.get(i, i) for i in e.data.get("step_ids", []))
        return f"{e.data.get('by') or e.actor} finished: {done}" if done else None
    who = e.data.get("by") or e.actor
    if e.type in ("closed", "escalated") and e.data.get("reason") and who != ENGINE:
        return f"{e.type} by {who}: {e.data['reason']}"
    return None


def _closed_by_people(case: Case) -> bool:
    closing = [e for e in case.history if e.type == "closed"]
    return bool(closing) and (closing[-1].data.get("by") or closing[-1].actor) != ENGINE


def _links(case: Case, scope: str) -> list[str]:
    """Knowledge hangs on a flat or a building, never on a single stay."""
    h = get_hierarchy()
    kind = "building" if scope == "building" else "unit"
    found = [x for i in case.scope_ids if (x := h.find(i, kind))]
    if not found and case.building_id:
        found = [case.building_id]
    return list(dict.fromkeys(found))


def _known(kb: KBStore, links: set[str]) -> list[KBRevision]:
    found = []
    for entry_id in kb.entry_ids():
        rev = latest_approved(kb, entry_id)
        if rev and (not links or links & set(rev.links)):
            found.append(rev)
    return found


def _prompt(case: Case, notes: dict[str, str], known: list[KBRevision]) -> str:
    lines = "\n".join(f"- [{nid}] {text}" for nid, text in notes.items())
    have = "\n\n".join(f"### {r.title}\n{r.body}" for r in known) or "(none)"
    return (
        "A guest problem was solved by our staff. Decide whether the solution taught something "
        "that a colleague or the guest assistant should know next time at this place. Use ONLY "
        "the staff notes below. Do not repeat what the existing entries already say. Never "
        "write door, keypad, key-box or Wi-Fi codes, passwords, phone numbers or prices. If "
        "nothing new and reusable was learned, set worth_adding to false.\n\n"
        f"Case: {case.title}\n\nStaff notes:\n{lines}\n\nExisting entries for this place:\n{have}"
    )


async def draft_kb_add(
    case: Case, kb: KBStore, *, gemini: GeminiClient | None = None, now: datetime | None = None
) -> KBFix | None:
    """Draft one pending 'add' suggestion from a solved case, or None if it taught nothing new."""
    if case.status == "open" or not _closed_by_people(case):
        return None
    entry_id = entry_id_for(case.case_id)
    if kb.revisions(entry_id):
        return None
    notes = _notes(case)
    if not notes:
        return None
    scope_links = set(_links(case, "unit")) | ({case.building_id} if case.building_id else set())
    draft = await (gemini or learn.get_gemini()).generate(
        _prompt(case, notes, _known(kb, scope_links)), KBAddDraft, key=f"kb_add/{case.case_id}"
    )
    used = [n for n in draft.used if n in notes]
    if not draft.worth_adding or not used or not draft.body.strip():
        return None  # grounding: an entry that cites no real staff note is dropped
    ts = now or case.history[-1].ts
    links = _links(case, draft.scope)
    refs = [f"{CASE_SOURCE}:{n}" for n in used]
    proposed = KBRevision(
        entry_id=entry_id,
        revision=1,
        title=mask_text(draft.title),
        body=mask_text(draft.body),
        links=links,
        status="pending",
        approved_by=None,
        evidence=refs,
        ts=ts,
    )
    placeholder = proposed.model_copy(update={"body": NO_ENTRY_YET, "status": "draft"})
    fix = KBFix(
        entry_id=entry_id,
        reason=f"New entry learned from solved case '{case.title}': {draft.reason}",
        rule=None,
        current=placeholder,
        proposed=proposed,
        evidence=[
            Evidence(label=notes[n][:120], source_file=CASE_SOURCE, source_id=n) for n in used
        ],
    )
    kb.append_revision(proposed)
    kb.put_fix(fix)
    return fix


def solved_cases(store: Store, skip: set[str] | None = None) -> list[Case]:
    cases = []
    for row in store.query(CLOSED_SQL):
        if skip and row["case_id"] in skip:
            continue
        case = fold(history(store, row["t"], row["case_id"]).get(row["case_id"], []))
        if case is not None:
            cases.append(case)
    return cases


async def suggest_from_solved_cases(
    store: Store, kb: KBStore, *, gemini: GeminiClient | None = None
) -> list[KBFix]:
    """Each solved case is looked at once per process; a drafted entry id is never drafted twice."""
    seen = store.memo.setdefault(SEEN, set())
    fixes = []
    for case in solved_cases(store, skip=seen):
        seen.add(case.case_id)
        try:
            if fix := await draft_kb_add(case, kb, gemini=gemini):
                fixes.append(fix)
        except Exception:
            log.exception("kb add draft failed for %s", case.case_id)  # never block the engine
    return fixes
