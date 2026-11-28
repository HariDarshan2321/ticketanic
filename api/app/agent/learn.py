"""Learning loop: stale KB entries (A10) and closed cases without a card (A11) become drafts
that only go live after a named staff member approves them."""

import json
from datetime import datetime
from functools import lru_cache

import yaml
from pydantic import BaseModel, Field, ValidationError

from app import fixtures
from app.agent.kb_store import (
    CardStore,
    KBStore,
    MemoryCardStore,
    MemoryKBStore,
    latest_approved,
)
from app.contracts import (
    ApprovalRequest,
    ApprovalStatus,
    Card,
    CardRecord,
    Case,
    Evidence,
    Fact,
    KBFix,
    KBRevision,
)
from app.contracts.common import BERLIN
from app.extract.gemini import GeminiClient, get_gemini
from app.settings import get_settings

# Rows from these sources are guest words (claims); they must never back a KB change.
GUEST_CLAIM_SOURCES = frozenset({"conversations.json", "messages"})
DRAFT_STATUSES: frozenset[ApprovalStatus] = frozenset({"draft", "pending"})


class GuestClaimError(ValueError):
    """A guest claim was offered as evidence for a fact."""


class StaleHit(BaseModel):
    """A rule found a KB entry that newer facts contradict."""

    entry_id: str
    rule: str | None = None
    reason: str
    facts: list[Fact] = Field(min_length=1)
    evidence: list[Evidence] = Field(default_factory=list)


class KBDraft(BaseModel):
    title: str
    body: str = Field(description="Full corrected entry in Markdown, same style as the old one.")
    change_summary: str


class CardDraft(BaseModel):
    card: Card
    summary: str = Field(description="One plain-language sentence for the reviewer.")


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(BERLIN)


def _approver(request: ApprovalRequest) -> str:
    name = request.approver.strip()
    if not name:
        raise ValueError("approver name is required")
    if request.action == "edit" and not (request.edited_text or "").strip():
        raise ValueError("edited_text is required for edit")
    return name


def _status(request: ApprovalRequest) -> ApprovalStatus:
    return "rejected" if request.action == "reject" else "approved"


# --- A10 knowledge ---------------------------------------------------------------------------


def latest_kb(store: KBStore, entry_id: str) -> KBRevision | None:
    return latest_approved(store, entry_id)


def _pending(store: KBStore, entry_id: str) -> KBRevision | None:
    return next((r for r in store.revisions(entry_id) if r.status == "pending"), None)


def _check_not_guest(hit: StaleHit) -> None:
    sources = {f.source_file for f in hit.facts} | {e.source_file for e in hit.evidence}
    if sources & GUEST_CLAIM_SOURCES:
        raise GuestClaimError("guest claims cannot correct the knowledge base")


async def draft_kb_fix(
    hit: StaleHit,
    store: KBStore,
    *,
    gemini: GeminiClient | None = None,
    now: datetime | None = None,
) -> KBFix:
    _check_not_guest(hit)
    current = latest_kb(store, hit.entry_id)
    if current is None:
        raise LookupError(f"no approved revision for {hit.entry_id}")
    if pending := [f for f in list_kb_fixes(store, "pending") if f.entry_id == hit.entry_id]:
        return pending[0]
    facts = "\n".join(
        f"- {f.attribute} = {f.value} (since {f.ts:%d.%m.%Y}, {f.source_file}:{f.source_id})"
        for f in hit.facts
    )
    prompt = (
        "Correct this knowledge-base entry for guests so it matches the newer facts. Keep the "
        "structure, language and tone; change only what the facts contradict; drop details "
        "the facts make wrong instead of guessing replacements.\n"
        f"Why: {hit.reason}\n\nNewer facts:\n{facts}\n\n"
        f"Current entry '{current.title}':\n{current.body}"
    )
    draft = await (gemini or get_gemini()).generate(prompt, KBDraft, key=f"kb_fix/{hit.entry_id}")
    refs = list(dict.fromkeys(f"{f.source_file}:{f.source_id}" for f in hit.facts))
    proposed = KBRevision(
        entry_id=hit.entry_id,
        revision=store.revisions(hit.entry_id)[-1].revision + 1,
        title=draft.title or current.title,
        body=draft.body,
        links=current.links,
        status="pending",
        approved_by=None,
        evidence=refs,
        ts=_now(now),
    )
    evidence = hit.evidence or [
        Evidence(
            label=f"{f.attribute}: {f.value}", source_file=f.source_file, source_id=f.source_id
        )
        for f in hit.facts
    ]
    fix = KBFix(
        entry_id=hit.entry_id,
        reason=hit.reason,
        rule=hit.rule,
        current=current,
        proposed=proposed,
        evidence=evidence,
    )
    store.append_revision(proposed)
    store.put_fix(fix)
    return fix


def list_kb_fixes(store: KBStore, status: ApprovalStatus) -> list[KBFix]:
    result = []
    for fix in store.fixes():
        rows = {r.revision: r for r in store.revisions(fix.entry_id)}
        fix.proposed = rows.get(fix.proposed.revision, fix.proposed)
        if fix.proposed.status == status:
            result.append(fix)
    return result


def review_kb_fix(
    store: KBStore, entry_id: str, request: ApprovalRequest, *, now: datetime | None = None
) -> KBRevision:
    approver = _approver(request)
    pending = _pending(store, entry_id)
    if pending is None:
        raise LookupError(f"no pending fix for {entry_id}")
    decided = pending.model_copy(
        update={"status": _status(request), "approved_by": approver, "ts": _now(now)}
    )
    if request.action == "edit":
        decided.body = request.edited_text or ""
    store.append_revision(decided)
    return decided


# --- A11 cards -------------------------------------------------------------------------------


def card_yaml(card: Card) -> str:
    return yaml.safe_dump(card.model_dump(mode="json"), sort_keys=False, allow_unicode=True)


def active_cards(store: CardStore) -> list[Card]:
    """Newest approved version per card: what the engine matches against."""
    active: dict[str, Card] = {}
    for record in store.card_records():
        if record.status == "approved":
            active[record.card_id] = record.card
    return list(active.values())


def list_cards(store: CardStore, status: ApprovalStatus | None = None) -> list[CardRecord]:
    return [r for r in store.card_records() if status is None or r.status == status]


async def draft_card(
    case: Case,
    store: CardStore,
    *,
    gemini: GeminiClient | None = None,
    now: datetime | None = None,
) -> CardRecord:
    if case.status == "open":
        raise ValueError(f"case {case.case_id} is still open")
    if case.card_id is not None:
        raise ValueError(f"case {case.case_id} already followed card {case.card_id}")
    existing = [r for r in store.card_records() if case.case_id in r.card.source]
    if drafts := [r for r in existing if r.status in DRAFT_STATUSES]:
        return drafts[-1]
    history = "\n".join(
        f"{e.ts:%d.%m %H:%M} {e.type} by {e.actor}: {json.dumps(e.data, ensure_ascii=False)}"
        for e in case.history
    )
    examples = "\n---\n".join(card_yaml(c) for c in active_cards(store)[:2])
    prompt = (
        "A case was handled by hand without a playbook card. Write a reusable card so the next "
        "similar case gets the same steps automatically. Generic steps only: no names, phone "
        "numbers, door codes or money amounts. Use {placeholders} for times. id is snake_case.\n"
        f"Case: {case.title} (scope {case.scope}, priority {case.priority}, "
        f"team {case.owner.team}, closed as {case.status})\n"
        f"Steps taken: {[s.text for s in case.steps]}\nGuest line used: {case.guest_line}\n"
        f"History:\n{history}\n\nExisting cards for format:\n{examples}"
    )
    draft = await (gemini or get_gemini()).generate(prompt, CardDraft, key=f"card/{case.case_id}")
    versions = [r.version for r in store.card_records(draft.card.id)]
    source = draft.card.source
    if case.case_id not in source:
        source = f"{source}; drafted from case {case.case_id}"
    card = Card.model_validate(
        {**draft.card.model_dump(), "version": max(versions, default=0) + 1, "source": source}
    )
    record = CardRecord(
        card_id=card.id,
        version=card.version,
        status="draft",
        approved_by=None,
        ts=_now(now),
        yaml=card_yaml(card),
        card=card,
        summary=draft.summary,
    )
    store.append_card(record)
    return record


def _edited_card(text: str, draft: CardRecord) -> Card:
    try:
        raw = yaml.safe_load(text)
        card = Card.model_validate(raw)
    except (yaml.YAMLError, ValidationError) as exc:
        raise ValueError(f"edited card is not a valid card: {exc}") from exc
    if card.id != draft.card_id:
        raise ValueError("edited card must keep its id")
    return card.model_copy(update={"version": draft.version})


def review_card(
    store: CardStore, card_id: str, request: ApprovalRequest, *, now: datetime | None = None
) -> CardRecord:
    approver = _approver(request)
    drafts = [r for r in store.card_records(card_id) if r.status in DRAFT_STATUSES]
    if not drafts:
        raise LookupError(f"no draft for card {card_id}")
    draft = drafts[-1]
    decided = draft.model_copy(
        update={"status": _status(request), "approved_by": approver, "ts": _now(now)}
    )
    if request.action == "edit":
        decided.card = _edited_card(request.edited_text or "", draft)
        decided.yaml = card_yaml(decided.card)
    store.append_card(decided)
    return decided


# --- shared stores ---------------------------------------------------------------------------


@lru_cache
def get_kb_store() -> KBStore:
    if not get_settings().use_fixtures:
        from app.agent.kb_clickhouse import ClickHouseKBStore
        from app.engine.store import get_store

        return ClickHouseKBStore(get_store())
    store = MemoryKBStore()
    for fix in fixtures.kb_fixes():
        store.append_revision(fix.current)
        store.append_revision(fix.proposed)
        store.put_fix(fix)
    return store


@lru_cache
def get_card_store() -> CardStore:
    if not get_settings().use_fixtures:
        from app.agent.kb_clickhouse import ClickHouseCardStore
        from app.engine.store import get_store

        return ClickHouseCardStore(get_store())
    store = MemoryCardStore()
    for record in fixtures.cards():
        store.append_card(record)
    return store
