"""Case engine (E7, first slice): rule hits -> case_events; a case is the fold of its rows.

Opens, assigns, prioritises, adds evidence, closes when the rule stops firing; split is E7/E8.
"""

import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime, time, timedelta
from typing import Any

from app.contracts import Card, Case, CaseEvent, CaseSummary, Evidence, Owner, Step
from app.contracts.cards import StepSpec
from app.contracts.cases import Priority
from app.contracts.common import BERLIN
from app.engine.cards import match_card
from app.engine.mask import mask_record, mask_text
from app.engine.store import Store
from app.loader.hierarchy import Hierarchy, entity_type, get_hierarchy
from app.rules.runner import Hit

ENGINE = "engine"
# A double booking is about two stays, not the flat's fault: it never joins or hosts a unit case.
STANDALONE = frozenset({"R5"})
SLA = {"urgent": timedelta(0), "high": timedelta(hours=2), "low": timedelta(hours=24)}
WORKDAY_END = time(18, 0)
NO_CARD_TEAM = "unassigned"  # no card -> the copilot proposes the next step


def _ts(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def case_id_for(rule: str, scope_ids: list[str]) -> str:
    digest = hashlib.sha1(f"{rule}|{','.join(scope_ids)}".encode(), usedforsecurity=False)
    return f"c-{digest.hexdigest()[:12]}"


def due_at(priority: Priority, t: datetime) -> datetime:
    if priority == "medium":
        end_of_day = datetime.combine(t.astimezone(BERLIN).date(), WORKDAY_END, tzinfo=BERLIN)
        return end_of_day if t < end_of_day else t + timedelta(hours=1)
    return t + SLA[priority]


# --- reading ----------------------------------------------------------------------------------
def _row_to_event(row: dict[str, Any]) -> CaseEvent:
    return CaseEvent(
        case_id=row["case_id"],
        ts=row["ts"],
        seq=row["seq"],
        type=row["type"],
        data=json.loads(row["data"]),
        actor=row["actor"],
    )


def history(store: Store, t: datetime, case_id: str | None = None) -> dict[str, list[CaseEvent]]:
    sql = "SELECT * FROM case_events WHERE ts <= {t:DateTime64(3)}"
    params: dict[str, Any] = {"t": t}
    if case_id:
        sql += " AND case_id = {c:String}"
        params["c"] = case_id
    out: dict[str, list[CaseEvent]] = defaultdict(list)
    for row in store.query(sql + " ORDER BY case_id, ts, seq", params):
        out[row["case_id"]].append(_row_to_event(row))
    return out


def fold(events: list[CaseEvent]) -> Case | None:
    opened = next((e for e in events if e.type == "opened"), None)
    if opened is None:
        return None
    d = opened.data
    case = Case(
        case_id=opened.case_id,
        title=d["title"],
        lane=d.get("lane", "below"),
        scope=d["scope"],
        scope_ids=d["scope_ids"],
        parent_id=d.get("parent_id"),
        priority=d.get("priority", "medium"),
        owner=Owner(team=NO_CARD_TEAM),
        card_id=d.get("card_id"),
        status="open",
        city=d.get("city"),
        building_id=d.get("building_id"),
        steps=[Step(**s) for s in d.get("steps", [])],
        guest_line=d.get("guest_line"),
        escalate_at=d.get("escalate_at"),
        evidence=[Evidence(**e) for e in d.get("evidence", [])],
        history=events,
    )
    for e in events:
        apply_event(case, e)
    case.next_step = next((s.text for s in case.steps if s.state != "done"), None)
    return case


def apply_event(case: Case, e: CaseEvent) -> None:
    """Fold one event into a case in place; the caller refreshes next_step."""
    if e.type == "assigned":
        case.owner = Owner(team=e.data["team"], person=e.data.get("person"))
    elif e.type == "prioritised":
        case.priority = e.data["priority"]
        due = e.data.get("due_at")
        case.due_at = datetime.fromisoformat(due) if due else None
    elif e.type == "evidence_added":
        known = {(x.source_file, x.source_id, x.label) for x in case.evidence}
        for raw in e.data.get("evidence", []):
            item = Evidence(**raw)
            if (item.source_file, item.source_id, item.label) not in known:
                case.evidence.append(item)
    elif e.type == "dispatched":
        for step in case.steps:
            if step.id == e.data.get("step_id"):
                step.state, step.owner = "sent", e.data.get("to") or step.owner
        case.escalate_at = _ts(e.data.get("escalate_at"))
    elif e.type == "accepted":
        person = e.data.get("person")
        case.owner = Owner(team=e.data.get("team") or case.owner.team, person=person)
        for step in case.steps:
            if step.state != "done" and (step.id == e.data.get("step_id") or step.owner == person):
                step.state, step.owner = "accepted", person or step.owner
        case.escalate_at = None
    elif e.type == "step_done":
        for step in case.steps:
            if step.id in e.data.get("step_ids", []):
                step.state = "done"
    elif e.type == "escalated":
        case.owner = Owner(team=e.data.get("team") or case.owner.team, person=e.data.get("person"))
        case.escalate_at = None
    elif e.type == "split":
        case.child_ids = [*case.child_ids, *e.data.get("child_ids", [])]
    elif e.type == "fix_reported":
        case.fix_reported_by = e.data.get("by")
    elif e.type == "closed":
        case.status = e.data.get("close_as", "closed")


def cases_at(store: Store, t: datetime) -> list[Case]:
    folded = (fold(events) for events in history(store, t).values())
    return [c for c in folded if c is not None]


def summary(case: Case) -> CaseSummary:
    return CaseSummary(**case.model_dump(include=set(CaseSummary.model_fields)))


def masked(case: Case) -> Case:
    c = case.model_copy(deep=True)
    c.title = mask_text(c.title)
    c.next_step = mask_text(c.next_step) if c.next_step else None
    c.guest_line = mask_text(c.guest_line) if c.guest_line else None
    for s in c.steps:
        s.text = mask_text(s.text)
    for ev in c.evidence:
        ev.label = mask_text(ev.label)
    c.history = [h.model_copy(update={"data": mask_record(h.data)}) for h in c.history]
    return c


# --- people -----------------------------------------------------------------------------------
def cleaner_on_site(store: Store, t: datetime, unit_ids: list[str]) -> str | None:
    """First assignee of a job today on the first unit (nearest first) that has one."""
    today = t.astimezone(BERLIN).date().isoformat()
    rows = store.query(
        "SELECT entity_ids, payload FROM events WHERE kind = 'job' "
        "AND hasAny(entity_ids, {units:Array(String)}) ORDER BY ts, seq",
        {"units": unit_ids},
    )
    jobs = [
        (r["entity_ids"], p)
        for r in rows
        if str((p := json.loads(r["payload"])).get("scheduled_at") or "").startswith(today)
        and p.get("assignees")
    ]
    for unit in unit_ids:
        for ids, payload in jobs:
            if unit in ids:
                return str(payload["assignees"][0])
    return None


def _site_units(h: Hierarchy, anchor: str) -> list[str]:
    """The anchor's unit first, then the other units of its building."""
    unit = h.find(anchor, "unit")
    building = h.find(anchor, "building")
    siblings = sorted(
        u for u in h.parents if entity_type(u) == "unit" and h.find(u, "building") == building
    )
    return list(dict.fromkeys([*([unit] if unit else []), *(siblings if building else [])]))


def pick_person(
    store: Store, card: Card, t: datetime, site_units: list[str] | None = None
) -> str | None:
    """Cleaner on site (cleaner_on_site cards) or the team member on call today."""
    if card.pick_person == "cleaner_on_site" and site_units:
        if cleaner := cleaner_on_site(store, t, site_units):
            return cleaner
    elif card.pick_person == "named":
        return None
    rows = store.query(
        "SELECT entity_id, attribute, argMax(value, (ts, seq)) AS value FROM facts "
        "WHERE entity_type = 'person' AND ts <= {t:DateTime64(3)} "
        "AND attribute IN ('name', 'team', 'availability', 'kind') GROUP BY entity_id, attribute",
        {"t": t},
    )
    people: dict[str, dict[str, str]] = defaultdict(dict)
    for r in rows:
        people[r["entity_id"]][r["attribute"]] = r["value"]
    team = [p for p in people.values() if p.get("team") == card.owner_team and p.get("name")]
    local = t.astimezone(BERLIN)
    today = f"{local.day:02d}.{local.month:02d}"
    on_call = [p for p in team if re.search(r"(?i)\bon call\b", p.get("availability", ""))]
    dated = [p for p in on_call if today in p.get("availability", "")]
    # "On call this weekend: Sophie" names someone else, so skip phrases followed by a colon.
    plain = [p for p in on_call if not re.search(r"(?i)on call[^.]*:", p.get("availability", ""))]
    chosen = (dated or plain or on_call or [None])[0]
    return chosen["name"] if chosen else None


# --- writing ----------------------------------------------------------------------------------
class _Writer:
    def __init__(self, store: Store, t: datetime) -> None:
        self.store, self.t, self.rows = store, t, []

    def add(self, case_id: str, type_: str, data: dict[str, Any]) -> None:
        self.rows.append(
            CaseEvent(
                case_id=case_id,
                ts=self.t,
                seq=self.store.next_seq(),
                type=type_,
                data=data,
                actor=ENGINE,
            )
        )

    def flush(self) -> list[str]:
        self.store.insert_case_events(self.rows)
        return sorted({r.case_id for r in self.rows})


def _evidence(hit: Hit) -> list[dict[str, Any]]:
    return [
        e.model_copy(update={"label": mask_text(e.label)}).model_dump(mode="json")
        for e in hit.evidence
    ]


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:]


def step_owner(card: Card, owner: str | None, person: str | None) -> str | None:
    """Picked person for the card's field team or role (and for unowned steps), else a label."""
    if owner is None or owner == "field":
        return person
    if owner in ("on_call", "cleaner_on_site"):
        return person if owner == card.pick_person else owner
    if owner == card.owner_team and card.pick_person == "on_call":
        return person
    return owner


def _steps(card: Card | None, hit: Hit, person: str | None) -> list[dict[str, Any]]:
    if card is None:
        return []
    values = defaultdict(str, hit.data)
    specs = [StepSpec(text=s) if isinstance(s, str) else s for s in card.steps]
    return [
        {
            "id": f"s{i}",
            "text": _sentence(spec.text.format_map(values)),
            "owner": step_owner(card, spec.owner, person),
            "state": "todo",
        }
        for i, spec in enumerate(specs, start=1)
    ]


def _open(w: _Writer, case_id: str, hit: Hit, h: Hierarchy) -> None:
    card = match_card(hit)
    anchor = hit.data.get("unit_id") or hit.scope_ids[0]
    person = pick_person(w.store, card, w.t, _site_units(h, anchor)) if card else None
    city = h.find(anchor, "city")
    priority: Priority = card.priority if card else hit.data.get("priority") or "medium"
    escalate_at = (
        (w.t + timedelta(minutes=card.escalate_when.not_accepted_minutes)).isoformat()
        if card and card.escalate_when
        else None
    )
    w.add(
        case_id,
        "opened",
        {
            "rule": hit.rule,
            "title": mask_text(hit.data.get("title") or f"{hit.rule} on {anchor}"),
            "lane": hit.data.get("lane") or "below",
            "scope": card.scope if card else hit.scope,
            "scope_ids": hit.scope_ids,
            "unit_id": hit.data.get("unit_id") or None,
            "lock_id": hit.data.get("lock_id") or None,
            "card_id": card.id if card else None,
            "city": h.names.get(city) if city else None,
            "building_id": h.find(anchor, "building"),
            "steps": _steps(card, hit, person),
            "guest_line": card.guest_line if card else None,
            "escalate_at": escalate_at,
            "escalate_to": card.escalate_when.to if card and card.escalate_when else None,
            "evidence": _evidence(hit),
        },
    )
    team = card.owner_team if card else hit.data.get("owner_team") or NO_CARD_TEAM
    # The picked person is only suggested; they own the case once they accept the dispatch.
    w.add(case_id, "assigned", {"team": team, "person": None, "suggested": person})
    w.add(
        case_id,
        "prioritised",
        {"priority": priority, "due_at": due_at(priority, w.t).isoformat(), "why": hit.rule},
    )


def _add_evidence(w: _Writer, case_id: str, known: set[tuple[str, str, str]], hit: Hit) -> None:
    new = [e for e in _evidence(hit) if (e["source_file"], e["source_id"], e["label"]) not in known]
    if new:
        w.add(case_id, "evidence_added", {"rule": hit.rule, "evidence": new})
        known.update((e["source_file"], e["source_id"], e["label"]) for e in new)


def apply_hits(store: Store, t: datetime, hits: list[Hit], h: Hierarchy | None = None) -> list[str]:
    """Open or update cases for the hits at t; close rule cases whose condition cleared."""
    h = h or get_hierarchy()
    w = _Writer(store, t)
    visible = {cid: c for cid, evs in history(store, t).items() if (c := fold(evs)) is not None}
    open_cases = [c for c in visible.values() if c.status == "open"]
    known = {
        c.case_id: {(e.source_file, e.source_id, e.label) for e in c.evidence} for c in open_cases
    }
    # unit -> (case_id, rule) of an open case about that unit, including ones opened in this run
    hosts = {
        u: (c.case_id, opened_data(c).get("rule"))
        for c in open_cases
        if (u := opened_data(c).get("unit_id")) and opened_data(c).get("rule") not in STANDALONE
    }
    firing: set[str] = set()

    for hit in hits:
        cid = case_id_for(hit.rule, hit.scope_ids)
        host = None if hit.rule in STANDALONE else hosts.get(hit.data.get("unit_id") or "")
        # A finding about a unit joins the open case about that unit instead of opening another.
        if host is not None and host[0] != cid and host[1] != hit.rule:
            _add_evidence(w, host[0], known.setdefault(host[0], set()), hit)
            continue
        firing.add(cid)
        if cid in visible:
            if visible[cid].status == "open":
                _add_evidence(w, cid, known.setdefault(cid, set()), hit)
        elif cid not in known:
            # Not visible at t (maybe opened later before a rewind): open it as of t.
            _open(w, cid, hit, h)
            known[cid] = {(e["source_file"], e["source_id"], e["label"]) for e in _evidence(hit)}
            if hit.data.get("unit_id") and hit.rule not in STANDALONE:
                hosts.setdefault(hit.data["unit_id"], (cid, hit.rule))

    for case in open_cases:
        rule = opened_data(case).get("rule")
        if (
            rule
            and case.case_id not in firing
            and case.case_id == case_id_for(rule, case.scope_ids)
        ):
            reason = f"{rule} no longer fires"
            w.add(case.case_id, "closed", {"reason": reason, "close_as": "closed", "by": ENGINE})
    return w.flush()


def opened_data(case: Case) -> dict[str, Any]:
    return next(e.data for e in case.history if e.type == "opened")
