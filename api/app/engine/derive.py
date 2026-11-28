"""Facts that follow directly from a machine event (device telemetry), not from guest claims."""

import re

from app.contracts import Event, Fact

_BATTERY = re.compile(r"(?i)battery\D{0,30}?(\d{1,3})\s*%")
_UNREACHABLE = re.compile(r"(?i)\b(not reachable|unreachable|offline)\b")


def facts_from_event(event: Event, first_seq: int) -> list[Fact]:
    if event.kind != "device":
        return []
    locks = [i for i in event.entity_ids if i.startswith("sml-")]
    if not locks:
        return []
    text = str(event.payload.get("text") or "")
    lock = str(event.payload.get("refs", {}).get("smartLockResourceId") or locks[0])
    found: list[tuple[str, str]] = []
    if (m := _BATTERY.search(text)) is not None:
        found.append(("battery", m.group(1)))
    if _UNREACHABLE.search(text):
        found.append(("status", "unreachable"))
    return [
        Fact(
            entity_type="lock",
            entity_id=lock,
            attribute=attribute,
            value=value,
            ts=event.ts,
            seq=first_seq + i,
            source_file=event.source_file,
            source_id=event.source_id,
            confidence=1.0,
        )
        for i, (attribute, value) in enumerate(found)
    ]
