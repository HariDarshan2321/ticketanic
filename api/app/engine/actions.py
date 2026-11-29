"""Staff and field actions on a case (E7, E8): dispatch, accept, step done, escalate, verify, close.

Every action appends case_events at replay time; nothing is updated in place.
"""

import logging
import re
from collections import defaultdict
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Any

from pydantic_settings import BaseSettings

from app.contracts import Case, CaseEvent, Event, Fact
from app.engine.cards import approved_cards
from app.engine.cases import ENGINE, fold, history, opened_data
from app.engine.dispatch_text import pick_language, render
from app.engine.extraction import run_extractor
from app.engine.learning import card_store_for, draft_card_for
from app.engine.mask import mask_text
from app.engine.store import Store
from app.settings import Settings

log = logging.getLogger(__name__)


class EngineSettings(BaseSettings):
    model_config = Settings.model_config

    # "Sophie Wendt=+4917...;Marek Nowak=+49..." - allow-listed demo phones override people.json.
    dispatch_phones: str = ""


@lru_cache
def engine_settings() -> EngineSettings:
    return EngineSettings()


class ActionError(ValueError):
    pass


# --- helpers ----------------------------------------------------------------------------------
def notify_case(case: Case, kind: str, reason: str | None = None) -> None:
    """Fan a case event out to Slack / webhook; never lets a channel break the case flow."""
    from app.integrations import notify as hub

    try:
        hub.notify(hub.build_event(case, kind, reason))  # type: ignore[arg-type]
    except Exception as exc:
        log.warning("notify %s failed: %s", kind, type(exc).__name__)


def case_at(store: Store, case_id: str, t: datetime) -> Case:
    case = fold(history(store, t, case_id).get(case_id, []))
    if case is None:
        raise KeyError(case_id)
    return case


def _append(store: Store, case_id: str, t: datetime, type_: str, data: dict[str, Any], actor: str):
    store.insert_case_events(
        [CaseEvent(case_id=case_id, ts=t, seq=store.next_seq(), type=type_, data=data, actor=actor)]
    )


def _people(store: Store, t: datetime) -> dict[str, dict[str, str]]:
    rows = store.query(
        "SELECT entity_id, attribute, argMax(value, (ts, seq)) AS value FROM facts "
        "WHERE entity_type = 'person' AND ts <= {t:DateTime64(3)} GROUP BY entity_id, attribute",
        {"t": t},
    )
    people: dict[str, dict[str, str]] = defaultdict(dict)
    for r in rows:
        people[r["entity_id"]][r["attribute"]] = r["value"]
    return people


def allowed_phone(person: str) -> str | None:
    for pair in engine_settings().dispatch_phones.split(";"):
        name, _, number = pair.partition("=")
        if name.strip() == person and number.strip():
            return number.strip()
    return None


def phone_for(store: Store, person: str, t: datetime) -> str | None:
    """Allow-listed phone, else the data-pack phone (only ever used for mocked sends)."""
    return allowed_phone(person) or next(
        (p.get("phone") for p in _people(store, t).values() if p.get("name") == person), None
    )


def person_language(store: Store, person: str, t: datetime) -> str:
    known = next((p for p in _people(store, t).values() if p.get("name") == person), {})
    return pick_language(known.get("languages"))


def suggested_person(case: Case) -> str | None:
    for e in case.history:
        if e.type == "assigned" and e.data.get("suggested"):
            return e.data["suggested"]
    return case.owner.person


def _card_minutes(case: Case) -> int | None:
    card = next((c for c in approved_cards() if c.id == case.card_id), None)
    return card.escalate_when.not_accepted_minutes if card and card.escalate_when else None


def lead_for(store: Store, team: str, t: datetime) -> str | None:
    """A manager or lead in the team (description says so), for escalation."""
    for p in _people(store, t).values():
        if p.get("team") == team and re.search(r"(?i)\b(manager|lead)\b", p.get("description", "")):
            return p.get("name")
    return None


# --- actions ----------------------------------------------------------------------------------
def dispatch(
    store: Store,
    case_id: str,
    t: datetime,
    step_id: str | None = None,
    to_person: str | None = None,
    actor: str = "staff",
) -> tuple[Case, str, bool]:
    """Send the current (or given) step on WhatsApp; returns (case, message id, mocked)."""
    from app.integrations import vonage

    case = case_at(store, case_id, t)
    if case.status != "open":
        raise ActionError("case is not open")
    open_steps = [s for s in case.steps if s.state != "done"]
    person = to_person or case.owner.person or suggested_person(case)
    if not person:
        raise ActionError("nobody to dispatch to")
    # Steps owned by the guest or another team are never sent to the field person.
    ours = {None, person, suggested_person(case), case.owner.person}
    mine = [s for s in open_steps if s.owner in ours]
    step = next((s for s in open_steps if s.id == step_id), None) if step_id else None
    if step is not None and step.owner not in ours:
        raise ActionError(f"step belongs to {step.owner}")
    step = step or next(iter(mine), None)
    if step is None:
        raise ActionError("case has no open step for this person")
    phone = phone_for(store, person, t)
    if not phone:
        raise ActionError(f"no phone for {person}")
    # Real sends go only to DISPATCH_PHONES; data-pack numbers belong to invented people.
    force_mock = allowed_phone(person) is None
    if force_mock and not vonage.messages_mocked():
        log.warning("dispatch: %s not in DISPATCH_PHONES, send mocked", person)
    others = [s.text for s in mine if s.id != step.id]
    due = f"{case.due_at:%H:%M}" if case.due_at else None
    language = person_language(store, person, t)
    text = mask_text(render(language, case.title, step.text, others, due))
    sent = vonage.send_whatsapp(
        phone,
        text,
        case_id=case_id,
        step_id=step.id,
        language=language,
        force_mock=force_mock,
    )
    minutes = _card_minutes(case)
    escalate_at = (t + timedelta(minutes=minutes)).isoformat() if minutes else None
    _append(
        store,
        case_id,
        t,
        "dispatched",
        {
            "step_id": step.id,
            "to": person,
            "channel": "whatsapp",
            "message_id": sent.message_uuid,
            "mocked": sent.mocked,
            "text": text,
            "escalate_at": escalate_at,
        },
        actor,
    )
    return case_at(store, case_id, t), sent.message_uuid, sent.mocked


def escalate(store: Store, case_id: str, t: datetime, reason: str, actor: str = "staff") -> Case:
    case = case_at(store, case_id, t)
    if case.status != "open":
        raise ActionError("case is not open")
    data = opened_data(case)
    team = data.get("escalate_to") or case.owner.team
    base_team = next(
        (c.owner_team for c in approved_cards() if c.id == case.card_id), case.owner.team
    )
    person = lead_for(store, base_team, t)
    previous = case.owner.person or suggested_person(case)
    _append(
        store,
        case_id,
        t,
        "escalated",
        {"from": previous, "team": team, "person": person, "reason": reason},
        actor,
    )
    escalated = case_at(store, case_id, t)
    notify_case(escalated, "escalated", reason)
    return escalated


def close(store: Store, case_id: str, t: datetime, reason: str, close_as: str, actor: str) -> Case:
    case = case_at(store, case_id, t)
    if case.status != "open":
        raise ActionError("case is not open")
    _append(
        store, case_id, t, "closed", {"reason": reason, "close_as": close_as, "by": actor}, actor
    )
    closed = case_at(store, case_id, t)
    draft_card_for(closed, card_store_for(store))
    notify_case(closed, "closed", reason)
    return closed


def verify(
    store: Store, case_id: str, t: datetime, guest_informed: bool, actor: str = "staff"
) -> Case:
    case = case_at(store, case_id, t)
    if case.status != "open":
        raise ActionError("case is not open")
    if case.fix_reported_by is None:
        raise ActionError("no fix reported yet")
    told = any(e.type == "guest_told" for e in case.history)
    if guest_informed and case.guest_line and not told:
        _append(store, case_id, t, "guest_told", {"text": case.guest_line, "by": actor}, actor)
    card = next((c for c in approved_cards() if c.id == case.card_id), None)
    close_as = card.close_as if card else "closed"
    return close(store, case_id, t, "fix verified by staff", close_as, actor)


def assign(store: Store, case_id: str, t: datetime, person: str, team: str, actor: str) -> Case:
    case = case_at(store, case_id, t)
    if case.status != "open":
        raise ActionError("case is not open")
    _append(store, case_id, t, "assigned", {"team": team, "person": person}, actor)
    return case_at(store, case_id, t)


def add_note(store: Store, case_id: str, t: datetime, text: str, actor: str) -> Case:
    case_at(store, case_id, t)
    evidence = {"label": mask_text(f"Note: {text}"), "source_file": "note", "source_id": actor}
    _append(store, case_id, t, "evidence_added", {"evidence": [evidence]}, actor)
    return case_at(store, case_id, t)


def escalate_due(store: Store, t: datetime, cases: list[Case]) -> list[str]:
    """E8 timer: open cases whose escalate_at has passed without an accepted step."""
    changed = []
    for case in cases:
        if case.status == "open" and case.escalate_at and case.escalate_at <= t:
            minutes = _card_minutes(case)
            escalate(store, case.case_id, t, f"not accepted within {minutes} min", ENGINE)
            changed.append(case.case_id)
    return changed


# --- field replies (WhatsApp) -----------------------------------------------------------------
_DONE = re.compile(
    r"(?i)\b(done|finished|fixed|changed|replaced|erledigt|fertig|gemacht|works|working"
    r"|fixt|fixte|repariert|behoben|läuft wieder|works again)\b"
)
_NOT = re.compile(r"(?i)\b(not|n't|doesn't|don't|isn't|still|nicht|kein|keine|noch|no)\b|n't\b")


def keyword_reply(text: str) -> dict[str, Any]:
    """Fallback reading of a voice note: done only without a negation in the same sentence."""
    done = False
    for sentence in re.split(r"[.!?;\n]", text):
        if _DONE.search(sentence) and not _NOT.search(sentence):
            done = True
        elif _NOT.search(sentence):
            return {"done": False, "battery_replaced": False}
    return {"done": done, "battery_replaced": done and bool(re.search(r"(?i)batter", text))}


def interpret_voice(text: str, task: str, source_id: str) -> dict[str, Any]:
    """A3 field_reply when it answers (live, or a recording); keywords otherwise."""
    try:
        from app.extract.extractors import field_reply

        result, live = run_extractor(field_reply, text, task, source_id=source_id)
        answered = live or result.done or result.facts or result.accepted is not None
        if answered:
            done = result.done and not result.issues
            battery = any("batter" in f.attribute.lower() for f in result.facts)
            return {"done": done, "battery_replaced": done and battery}
    except Exception:
        log.warning("field_reply extraction failed for %s", source_id, exc_info=True)
    return keyword_reply(text)


def apply_field_event(store: Store, event: Event, t: datetime) -> str | None:
    """Store a WhatsApp reply / voice note at replay time t and update its case."""
    case_id = event.payload.get("case_id")
    stored = event.model_copy(update={"ts": t, "seq": store.next_seq(), "entity_ids": []})
    try:
        case = case_at(store, case_id, t) if case_id else None
    except KeyError:
        case = None
    if case is not None:
        stored = stored.model_copy(update={"entity_ids": case.scope_ids})
    store.insert_events([stored])
    if case is None or case.status != "open":
        return None
    step_id = event.payload.get("step_id")
    person = next((s.owner for s in case.steps if s.id == step_id), None) or suggested_person(case)
    actor = person or str(event.actor)

    if event.kind == "field_reply":
        reply = event.payload.get("reply")
        text = mask_text(str(event.payload.get("text") or ""))
        said = {"kind": "reply", "person": person, "text": text}
        _append(store, case.case_id, t, "evidence_added", {"evidence": [], "field": said}, actor)
        if reply == "accept":
            _append(
                store, case.case_id, t, "accepted", {"step_id": step_id, "person": person}, actor
            )
        elif reply == "cannot":
            escalate(store, case.case_id, t, f"{person} cannot do it", actor)
        return case.case_id

    transcript = str(event.payload.get("transcript") or "")
    task = next((s.text for s in case.steps if s.id == step_id), case.title)
    meaning = interpret_voice(transcript, task, str(event.source_id))
    evidence = {
        "label": mask_text(f"Voice note from {person}: {transcript[:120]}"),
        "source_file": event.source_file,
        "source_id": event.source_id,
    }
    said = {"kind": "voice", "person": person, "text": mask_text(transcript)}
    _append(
        store, case.case_id, t, "evidence_added", {"evidence": [evidence], "field": said}, actor
    )
    if not meaning["done"]:
        return case.case_id
    if case.owner.person is None:
        _append(store, case.case_id, t, "accepted", {"step_id": step_id, "person": person}, actor)
    # Only this person's steps (or the dispatched one); unowned steps stay open.
    mine = [
        s.id for s in case.steps if s.state != "done" and (s.owner == person or s.id == step_id)
    ]
    _append(store, case.case_id, t, "step_done", {"step_ids": mine, "by": person}, actor)
    lock = opened_data(case).get("lock_id")
    if meaning["battery_replaced"] and lock:
        # What the field said, not an invented reading; R1 keeps using the device's battery value.
        store.insert_facts(
            [
                Fact(
                    entity_type="lock",
                    entity_id=lock,
                    attribute="battery_replaced",
                    value="true",
                    ts=t,
                    seq=store.next_seq(),
                    source_file=event.source_file,
                    source_id=event.source_id,
                    confidence=0.9,
                )
            ]
        )
    remaining = [s for s in case.steps if s.state != "done" and s.id not in mine]
    if not remaining:
        _append(store, case.case_id, t, "fix_reported", {"by": person or actor}, actor)
    return case.case_id


def drain_field_events(store: Store, t: datetime, seen: set[str]) -> list[str]:
    """Take new WhatsApp events from the Vonage webhook (A4) into the engine."""
    from app.integrations import vonage

    changed = []
    for event in list(vonage.EVENTS):
        if event.source_id in seen:
            continue
        if store.has_event(event.source_file, event.source_id):
            seen.add(event.source_id)
            continue
        # LAST_TASK ties a bare "1" to the latest task sent to that number.
        cid = apply_field_event(store, event, t)
        seen.add(event.source_id)
        if cid:
            changed.append(cid)
    return changed
