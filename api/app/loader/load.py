"""Load the Arbio data pack into ClickHouse as events, facts, KB revisions and messages (E1).

`build_rows` is pure (no database); `load` truncates and inserts, so re-running is idempotent.
Run: `uv run python -m app.loader.load`.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from app.contracts import Event, Fact
from app.engine.store import KB_COLS, MESSAGE_COLS, Store
from app.loader.extract import comparable_attributes, night_window
from app.loader.hierarchy import Hierarchy, entity_type
from app.loader.pack import Pack, parse_ts, read_pack


@dataclass
class Rows:
    events: list[Event] = field(default_factory=list)
    facts: list[Fact] = field(default_factory=list)
    kb: list[list[Any]] = field(default_factory=list)
    messages: list[list[Any]] = field(default_factory=list)


def heating_kind(text: str | None) -> str | None:
    if not text:
        return None
    low = text.lower()
    return "own_boiler" if "boiler" in low or "therme" in low else "central"


class _Builder:
    def __init__(self, pack: Pack) -> None:
        self.pack = pack
        self.h = Hierarchy.from_pack(pack)
        self._events: list[dict[str, Any]] = []
        self._facts: list[dict[str, Any]] = []
        self._kb: list[dict[str, Any]] = []
        self._messages: list[dict[str, Any]] = []

    # A fact can never be newer than the snapshot it was read from.
    def known_at(self, value: str | None) -> datetime:
        if not value:
            return self.pack.snapshot
        return min(parse_ts(value), self.pack.snapshot)

    def fact(
        self,
        entity_id: str,
        attribute: str,
        value: Any,
        ts: datetime,
        source_file: str,
        source_id: str | None = None,
        confidence: float = 1.0,
        etype: str | None = None,
    ) -> None:
        if value is None or value == "":
            return
        if isinstance(value, bool):
            text = "true" if value else "false"
        elif isinstance(value, (list, dict)):
            text = json.dumps(value, ensure_ascii=False, sort_keys=True)
        else:
            text = str(value)
        self._facts.append(
            {
                "entity_type": etype or entity_type(entity_id),
                "entity_id": entity_id,
                "attribute": attribute,
                "value": text,
                "ts": ts,
                "source_file": source_file,
                "source_id": source_id or entity_id,
                "confidence": confidence,
            }
        )

    def event(
        self,
        ts: datetime,
        kind: str,
        entity_ids: list[str],
        payload: dict[str, Any],
        source_file: str,
        source_id: str,
        actor: str,
    ) -> None:
        self._events.append(
            {
                "ts": ts,
                "kind": kind,
                "entity_ids": self.h.with_ancestors([e for e in entity_ids if e]),
                "payload": payload,
                "source_file": source_file,
                "source_id": source_id,
                "actor": actor,
            }
        )

    # --- per file -------------------------------------------------------------------------
    def layers(self) -> None:
        for name in ("properties.json", "units.json"):
            for r in self.pack[name]:
                rid = r["resourceId"]
                ts = self.known_at(r.get("updatedAt"))
                profile = r.get("profile") or {}
                notes = (r.get("operationalInfo") or {}).get("notes")
                self.fact(rid, "layer", r.get("layer"), ts, name)
                self.fact(rid, "name", self.h.names.get(rid), ts, name)
                self.fact(rid, "parent", self.h.parent(rid), ts, name)
                self.fact(rid, "notes", notes, ts, name)
                self.fact(rid, "max_occupancy", r.get("maxOccupancy"), ts, name)
                technical = profile.get("technical") or {}
                self.fact(rid, "heating", heating_kind(technical.get("heating")), ts, name)
                address = profile.get("address") or {}
                if address.get("street"):
                    street = f"{address['street']} {address.get('houseNumber') or ''}".strip()
                    self.fact(rid, "address", street, ts, name)
                self.fact(
                    rid, "wifi_ssid", (profile.get("wifiDetails") or {}).get("ssid"), ts, name
                )
                for item in r.get("equipmentAndAmenities") or []:
                    self.fact(rid, f"amenity:{item['name']}", item.get("status"), ts, name)
                for step in (r.get("accessInfo") or {}).get("checkInSteps") or []:
                    lock = step.get("lock") or {}
                    self.fact(rid, "lock", lock.get("smartLockResourceId"), ts, name)
                    if lock.get("defaultCode"):
                        self.fact(rid, "door_code", lock["defaultCode"], ts, name)
                for attribute, value in comparable_attributes(notes).items():
                    self.fact(rid, attribute, value, ts, name, confidence=0.8)

    def locks(self) -> None:
        name = "smart_locks.json"
        for d in self.pack[name]["devices"]:
            rid = d["resourceId"]
            ts = self.known_at(d.get("lastSeenAt"))
            for attribute, key in (
                ("provider", "provider"),
                ("name", "name"),
                ("kind", "deviceKind"),
                ("status", "status"),
                ("battery", "batteryLevel"),
                ("lock_state", "lockState"),
            ):
                self.fact(rid, attribute, d.get(key), ts, name)
            self.fact(rid, "unit", self.h.find(rid, "unit"), ts, name)
            if d.get("lastSeenAt"):
                payload = {
                    "battery": d.get("batteryLevel"),
                    "status": d.get("status"),
                    "lock_state": d.get("lockState"),
                    "text": f"{d.get('name')} last seen",
                }
                self.event(parse_ts(d["lastSeenAt"]), "device", [rid], payload, name, rid, "System")
        for c in self.pack[name]["accessCodes"]:
            rid, ts = c["resourceId"], self.pack.snapshot
            self.fact(rid, "reservation", c.get("reservationResourceId"), ts, name)
            self.fact(rid, "lock", c.get("smartLockResourceId"), ts, name)
            self.fact(rid, "valid_from", c.get("validFrom"), ts, name)
            self.fact(rid, "valid_until", c.get("validUntil"), ts, name)
            self.fact(rid, "status", c.get("status"), ts, name)

    def reservations(self) -> None:
        name = "reservations.json"
        for r in self.pack[name]:
            rid = r["resourceId"]
            created = parse_ts(r["reservationCreatedAt"])
            ts = self.known_at(r["reservationCreatedAt"])
            guest = r.get("guest") or {}
            comp = guest.get("composition") or {}
            extras = [
                x.get("name") or x.get("type") for x in (r.get("pricing") or {}).get("extras") or []
            ]
            values = {
                "unit": r.get("unitResourceId"),
                "arrival": r.get("arrivalDate"),
                "departure": r.get("departureDate"),
                "check_in_time": r.get("checkInTime"),
                "check_out_time": r.get("checkOutTime"),
                "eta": (guest.get("trip") or {}).get("estimatedArrivalTime"),
                "guests": comp.get("numberOfGuests"),
                "children": comp.get("children"),
                "infants": comp.get("infants"),
                "pets": comp.get("pets"),
                "language": guest.get("preferredLanguage"),
                "guest_name": guest.get("fullName"),
                "payment_state": r.get("paymentState"),
                "state": r.get("lifecycleState"),
                "channel": r.get("channelName"),
                "extras": extras or None,
            }
            for attribute, value in values.items():
                # The ETA is what the guest told us: a claim, so lower confidence.
                confidence = 0.6 if attribute == "eta" else 1.0
                self.fact(rid, attribute, value, ts, name, confidence=confidence)
            payload = {
                "arrival": r.get("arrivalDate"),
                "departure": r.get("departureDate"),
                "state": r.get("lifecycleState"),
                "channel": r.get("channelName"),
                "guest_name": guest.get("fullName"),
            }
            self.event(created, "booking", [rid], payload, name, rid, "channel_manager")

    def conversations(self) -> None:
        name = "conversations.json"
        for conv in self.pack[name]:
            cid, rsv = conv["id"], conv.get("reservationResourceId") or ""
            ts = self.known_at(conv.get("latestActivityAt"))
            for attribute, value in (
                ("reservation", rsv),
                ("channel", conv.get("type")),
                ("has_unread", bool(conv.get("hasUnreadMessages"))),
            ):
                self.fact(cid, attribute, value, ts, name, etype="conversation")
            for m in conv.get("messages") or []:
                if m.get("isIncoming"):
                    kind, sender = "guest_msg", "guest"
                elif m.get("isAutomation"):
                    kind, sender = "bot_msg", "bot"
                else:
                    kind, sender = "staff_msg", "staff"
                at = parse_ts(m["date"])
                channel = m.get("communicationType") or conv.get("type") or ""
                payload = {"text": m.get("body") or "", "conversation_id": cid, "channel": channel}
                actor = m.get("sentBy") or sender
                self.event(at, kind, [rsv], payload, name, m["id"], actor)
                self._messages.append(
                    {
                        "conversation_id": cid,
                        "reservation_id": rsv,
                        "ts": at,
                        "sender": sender,
                        "channel": channel,
                        "text": m.get("body") or "",
                    }
                )

    def knowledge(self) -> None:
        name = "knowledge.json"
        for k in self.pack[name]:
            rid, rev = k["resourceId"], k["latestRevision"]
            created = parse_ts(rev["createdAt"])
            links = [link["resourceId"] for link in k.get("links") or []]
            body = rev.get("bodyMarkdown") or ""
            self._kb.append(
                {
                    "entry_id": rid,
                    "revision": int(rev.get("revision") or 1),
                    "title": rev.get("title") or "",
                    "body": body,
                    "links": links,
                    "status": "approved" if k.get("status") == "published" else "draft",
                    "approved_by": rev.get("createdBy") or "",
                    "evidence": [],
                    "ts": created,
                }
            )
            payload = {"title": rev.get("title"), "revision": rev.get("revision")}
            self.event(created, "kb_change", links, payload, name, rid, rev.get("createdBy") or "")
            for linked in links:
                for attribute, value in comparable_attributes(body).items():
                    self.fact(
                        linked, attribute, value, self.known_at(rev["createdAt"]), name, rid, 0.8
                    )

    def people(self) -> None:
        name = "people.json"
        people = self.pack[name]
        by_id = {p["_id"]: p for p in people}
        ts = self.pack.snapshot
        for p in people:
            pid, attrs = p["_id"], p.get("attributes") or {}
            team = by_id.get(p.get("parent") or "", {}).get("name")
            night = night_window(attrs.get("availability"))
            contacts = p.get("contacts") or []
            for attribute, value in (
                ("kind", p.get("type")),
                ("name", p.get("name")),
                ("description", p.get("description")),
                ("team", team),
                ("languages", attrs.get("languages")),
                ("city", attrs.get("city")),
                ("availability", attrs.get("availability")),
                ("night_cover_start", night[0] if night else None),
                ("night_cover_end", night[1] if night else None),
                ("phone", next((c["value"] for c in contacts if c.get("type") == "phone"), None)),
            ):
                self.fact(pid, attribute, value, ts, name, etype="person")

    def jobs(self) -> None:
        name = "cleaning_and_repairs.json"
        for j in self.pack[name]:
            scheduled = (
                self.pack.local(j["scheduledDate"], j.get("scheduledTime"))
                if j.get("scheduledDate")
                else None
            )
            # An unscheduled job is only known to exist at the snapshot.
            at = (
                parse_ts(j["finishedAt"])
                if j.get("finishedAt")
                else scheduled or self.pack.snapshot
            )
            payload = {
                "name": j.get("name"),
                "department": j.get("department"),
                "status": j.get("status"),
                "notes": j.get("notes"),
                "assignees": j.get("assignees") or [],
                "scheduled_at": scheduled.isoformat() if scheduled else None,
            }
            ids = [j.get("unitResourceId"), j.get("reservationResourceId")]
            actor = ", ".join(j.get("assignees") or []) or "ops"
            self.event(at, "job", [i for i in ids if i], payload, name, str(j["jobId"]), actor)

    def emails(self) -> None:
        name = "emails.json"
        for e in self.pack[name]:
            sender = e.get("from") or {}
            payload = {
                "from": sender,
                "to": e.get("to") or [],
                "subject": e.get("subject"),
                "body": e.get("body"),
            }
            actor = sender.get("name") or sender.get("email") or ""
            self.event(parse_ts(e["receivedAt"]), "email", [], payload, name, e["id"], actor)

    # --- assemble -------------------------------------------------------------------------
    def build(self) -> Rows:
        self.layers()
        self.locks()
        self.reservations()
        self.conversations()
        self.knowledge()
        self.people()
        self.jobs()
        self.emails()
        seq = 0

        def number(rows: list[dict[str, Any]], key: tuple[str, ...]) -> list[dict[str, Any]]:
            nonlocal seq
            ordered = sorted(rows, key=lambda r: (r["ts"], *(str(r[k]) for k in key)))
            for row in ordered:
                seq += 1
                row["seq"] = seq
            return ordered

        events = number(self._events, ("source_file", "source_id"))
        facts = number(self._facts, ("source_file", "source_id", "entity_id", "attribute"))
        kb = number(self._kb, ("entry_id",))
        messages = number(self._messages, ("conversation_id",))
        return Rows(
            events=[Event(**e) for e in events],
            facts=[Fact(**f) for f in facts],
            kb=[[r[c] for c in KB_COLS] for r in kb],
            messages=[[r[c] for c in MESSAGE_COLS] for r in messages],
        )


def build_rows(pack: Pack) -> Rows:
    return _Builder(pack).build()


def load(store: Store, data_dir: Path) -> dict[str, int]:
    """Replace everything in the store with the data pack. Returns row counts per table."""
    rows = build_rows(read_pack(data_dir))
    store.truncate()
    store.insert_events(rows.events)
    store.insert_facts(rows.facts)
    store.insert_rows("kb_revisions", KB_COLS, rows.kb)
    store.insert_rows("messages", MESSAGE_COLS, rows.messages)
    store.reset_seq()
    return {t: store.count(t) for t in ("events", "facts", "kb_revisions", "messages")}


def main() -> None:
    from app.engine.store import get_store
    from app.settings import get_settings

    counts = load(get_store(), get_settings().data_dir)
    print(json.dumps(counts))


if __name__ == "__main__":
    main()
