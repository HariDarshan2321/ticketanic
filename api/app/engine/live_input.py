"""Staff live input (E10): validate, turn into an event (+ facts), same path as replay events."""

import uuid
from datetime import datetime
from typing import Any

from app.contracts import Event, Fact, InputRequest
from app.contracts.events import EventKind
from app.engine.store import MESSAGE_COLS, Store
from app.loader.hierarchy import Hierarchy, entity_type

SOURCE_FILE = "input"
KIND_TO_EVENT: dict[str, EventKind] = {
    "guest_message": "guest_msg",
    "device_value": "device",
    "booking": "booking",
    "note": "staff_input",
}
BOOKING_FIELDS = (
    "arrival",
    "departure",
    "check_in_time",
    "eta",
    "guests",
    "guest_name",
    "language",
    "pets",
)


class InputError(ValueError):
    pass


def _fact(entity_id: str, attribute: str, value: str, t: datetime, seq: int, src: str) -> Fact:
    return Fact(
        entity_type=entity_type(entity_id),
        entity_id=entity_id,
        attribute=attribute,
        value=value,
        ts=t,
        seq=seq,
        source_file=SOURCE_FILE,
        source_id=src,
        confidence=1.0,
    )


def _lock_of_unit(store: Store, unit_id: str, t: datetime) -> str | None:
    rows = store.query(
        "SELECT argMax(value, (ts, seq)) AS lock FROM facts WHERE entity_id = {u:String} "
        "AND attribute = 'lock' AND ts <= {t:DateTime64(3)}",
        {"u": unit_id, "t": t},
    )
    return rows[0]["lock"] if rows and rows[0]["lock"] else None


def _conversation_of(store: Store, reservation_id: str, t: datetime) -> str | None:
    rows = store.query(
        "SELECT entity_id FROM facts WHERE entity_type = 'conversation' AND attribute = "
        "'reservation' AND value = {r:String} AND ts <= {t:DateTime64(3)} LIMIT 1",
        {"r": reservation_id, "t": t},
    )
    return rows[0]["entity_id"] if rows else None


def build(
    body: InputRequest, store: Store, t: datetime, h: Hierarchy
) -> tuple[Event, list[Fact], list[list[Any]]]:
    """Event, facts and message rows for one input. Raises InputError when fields are missing."""
    src = f"in-{uuid.uuid4().hex[:12]}"
    facts: list[Fact] = []
    messages: list[list[Any]] = []
    payload: dict[str, Any] = dict(body.payload)
    ids = [i for i in (body.reservation_id, body.entity_id) if i]

    if body.kind == "device_value":
        if not (body.entity_id and body.attribute and body.value is not None):
            raise InputError("device_value needs entity_id, attribute and value")
        target = body.entity_id
        if body.attribute == "battery" and target.startswith("unt-"):
            target = _lock_of_unit(store, target, t) or target
        facts.append(_fact(target, body.attribute, body.value, t, store.next_seq(), src))
        payload |= {"attribute": body.attribute, "value": body.value, "text": body.text or ""}
        ids = [target, *ids]
    elif body.kind == "guest_message":
        if not (body.reservation_id and body.text):
            raise InputError("guest_message needs reservation_id and text")
        conv = _conversation_of(store, body.reservation_id, t) or f"conv-{body.reservation_id}"
        payload |= {"text": body.text, "conversation_id": conv, "channel": "input"}
        for attribute, value in (("reservation", body.reservation_id), ("has_unread", "true")):
            fact = _fact(conv, attribute, value, t, store.next_seq(), src)
            facts.append(fact.model_copy(update={"entity_type": "conversation"}))
        row = {
            "conversation_id": conv,
            "reservation_id": body.reservation_id,
            "ts": t,
            "seq": store.next_seq(),
            "sender": "guest",
            "channel": "input",
            "text": body.text,
        }
        messages.append([row[c] for c in MESSAGE_COLS])
    elif body.kind == "booking":
        unit = body.entity_id or str(body.payload.get("unit_id") or "")
        if not unit.startswith("unt-") or not body.payload.get("arrival"):
            raise InputError("booking needs entity_id (unit) and payload.arrival")
        rsv = body.reservation_id or f"rsv-{uuid.uuid4().hex[:12]}"
        values = {"unit": unit}
        values |= {k: str(body.payload[k]) for k in BOOKING_FIELDS if body.payload.get(k)}
        facts += [_fact(rsv, a, v, t, store.next_seq(), src) for a, v in values.items()]
        h.parents[rsv] = unit  # in memory only; the reservation's `unit` fact is the record
        payload |= {"reservation_id": rsv, **values}
        ids = [rsv, unit]
    else:
        if not body.text:
            raise InputError("note needs text")
        payload |= {"text": body.text}

    event = Event(
        ts=t,
        seq=store.next_seq(),
        kind=KIND_TO_EVENT[body.kind],
        entity_ids=h.with_ancestors(ids),
        payload=payload,
        source_file=SOURCE_FILE,
        source_id=src,
        actor="staff",
    )
    return event, facts, messages
