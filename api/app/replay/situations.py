"""Situations -> pending replay events (E3).

Each `whatCanStillHappen` item is a pending event. Items whose text starts with "If " are
conditional: they fire only on an explicit Fire (or a matching case action), never by time.
"""

from datetime import datetime
from typing import Any

from app.contracts import Event, ReplayEvent
from app.contracts.events import EventKind
from app.loader.hierarchy import Hierarchy
from app.loader.pack import Pack, parse_ts

SOURCE_FILE = "situations.json"

KIND_TO_EVENT: dict[str, EventKind] = {
    "guest_message": "guest_msg",
    "review": "guest_msg",
    "automation": "bot_msg",
    "partner_update": "staff_msg",
    "email": "email",
    "phone_call": "call",
    "device_event": "device",
    "cleaning": "job",
    "technician_note": "field_reply",
    "arrival": "booking",
    "checkout": "booking",
    "new_booking": "booking",
}


def is_conditional(text: str) -> bool:
    return text.lstrip().startswith("If ")


def _refs(raw: dict[str, Any]) -> dict[str, str]:
    return {k: v for k, v in (raw or {}).items() if isinstance(v, str) and v}


def pending_events(pack: Pack) -> list[ReplayEvent]:
    out: list[ReplayEvent] = []
    for situation in pack[SOURCE_FILE]:
        for i, item in enumerate(situation.get("whatCanStillHappen") or [], start=1):
            out.append(
                ReplayEvent(
                    event_id=f"rpl-{situation['id'].lower()}-{i:02d}",
                    at=parse_ts(item["at"]),
                    kind=item["kind"],
                    by=item.get("by") or "",
                    text=item["text"],
                    refs=_refs(item.get("refs") or {}),
                    conditional=is_conditional(item["text"]),
                    fired=False,
                )
            )
    return sorted(out, key=lambda e: (e.at, e.event_id))


def situation_refs(pack: Pack) -> dict[str, list[str]]:
    """event_id prefix -> entity ids named by the whole situation (its unit, reservation)."""
    out: dict[str, list[str]] = {}
    for situation in pack[SOURCE_FILE]:
        ids = [i for values in (situation.get("refs") or {}).values() for i in values]
        out[f"rpl-{situation['id'].lower()}-"] = ids
    return out


def to_event(
    item: ReplayEvent, ts: datetime, seq: int, hierarchy: Hierarchy, context: list[str]
) -> Event:
    ids = hierarchy.with_ancestors([*item.refs.values(), *context])
    return Event(
        ts=ts,
        seq=seq,
        kind=KIND_TO_EVENT.get(item.kind, "staff_input"),
        entity_ids=ids,
        payload={
            "text": item.text,
            "by": item.by,
            "replay_kind": item.kind,
            "conditional": item.conditional,
            "refs": item.refs,
        },
        source_file=SOURCE_FILE,
        source_id=item.event_id,
        actor=item.by or "system",
    )
