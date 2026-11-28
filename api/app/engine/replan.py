"""Re-plan and split (E7): a field report on a flat with an open stay case says the fix comes
after today -> the case splits into guest / flat / next-guest child cases."""

import json
import re
from datetime import date, datetime, timedelta
from typing import Any

from app.contracts import Case, CaseEvent
from app.contracts.common import BERLIN
from app.engine.cases import ENGINE, case_id_for, cases_at, due_at, opened_data
from app.engine.mask import mask_text
from app.engine.store import Store

WEEKDAYS = {
    "monday": 0, "montag": 0, "tuesday": 1, "dienstag": 1, "wednesday": 2, "mittwoch": 2,
    "thursday": 3, "donnerstag": 3, "friday": 4, "freitag": 4, "saturday": 5, "samstag": 5,
    "sunday": 6, "sonntag": 6,
}  # fmt: skip
_DELAY = re.compile(r"(?i)\b(arrives?|kommt|next|until|bis|on|am|only)\b")
_DATE = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.")
NEXT_GUEST_DAYS = 2  # a next arrival this close to the fix date is at risk


def fix_date(text: str, today: date) -> date | None:
    """The day a field report says the fix will happen, if it names one after today."""
    lower = text.lower()
    if re.search(r"\b(tomorrow|morgen)\b", lower):
        return today + timedelta(days=1)
    if (m := _DATE.search(text)) is not None:
        found = date(today.year, int(m.group(2)), int(m.group(1)))
        return found if found > today else None
    if not _DELAY.search(text):
        return None
    for name, weekday in WEEKDAYS.items():
        if re.search(rf"\b{name}\b", lower):
            return today + timedelta(days=(weekday - today.weekday() - 1) % 7 + 1)
    return None


def _facts(store: Store, t: datetime, entity_type: str) -> dict[str, dict[str, str]]:
    rows = store.query(
        "SELECT entity_id, attribute, argMax(value, (ts, seq)) AS value FROM facts "
        "WHERE entity_type = {e:String} AND ts <= {t:DateTime64(3)} GROUP BY entity_id, attribute",
        {"e": entity_type, "t": t},
    )
    out: dict[str, dict[str, str]] = {}
    for r in rows:
        out.setdefault(r["entity_id"], {})[r["attribute"]] = r["value"]
    return out


def _team(people: dict[str, dict[str, str]], keyword: str, city: str | None = None) -> str | None:
    teams = [
        p
        for p in people.values()
        if p.get("kind") == "Team" and keyword.lower() in p.get("description", "").lower()
    ]
    local = [p for p in teams if city and p.get("city") == city]
    return (local or teams or [{}])[0].get("name")


def _in_stay(stay: dict[str, str], today: date) -> bool:
    return stay.get("arrival", "") <= today.isoformat() < stay.get("departure", "")


def _stay_case(
    cases: list[Case], unit: str, stays: dict[str, dict[str, str]], today: date
) -> Case | None:
    """The open case about the guest staying in that flat now."""
    for c in cases:
        if c.status != "open" or c.parent_id or c.child_ids:
            continue
        if any(
            stays.get(i, {}).get("unit") == unit and _in_stay(stays[i], today) for i in c.scope_ids
        ):
            return c
    return None


def replan(store: Store, t: datetime) -> list[str]:
    reports = store.query(
        "SELECT source_id, ts, entity_ids, payload FROM events WHERE kind = 'field_reply' "
        "AND ts <= {t:DateTime64(3)} ORDER BY ts, seq",
        {"t": t},
    )
    if not reports:
        return []
    cases = cases_at(store, t)
    stays = _facts(store, t, "reservation")
    people = _facts(store, t, "person")
    today = t.astimezone(BERLIN).date()
    changed: list[str] = []
    for report in reports:
        payload = json.loads(report["payload"])
        text = str(payload.get("text") or payload.get("transcript") or "")
        unit = next((i for i in report["entity_ids"] if i.startswith("unt-")), None)
        fixed_on = fix_date(text, report["ts"].astimezone(BERLIN).date())
        if not unit or not fixed_on or fixed_on <= today:
            continue
        parent = _stay_case(cases, unit, stays, today)
        if parent is None:
            continue
        changed += _split(store, t, parent, unit, fixed_on, report, stays, people)
        cases = cases_at(store, t)
    return changed


def _split(
    store: Store,
    t: datetime,
    parent: Case,
    unit: str,
    fixed_on: date,
    report: dict[str, Any],
    stays: dict[str, dict[str, str]],
    people: dict[str, dict[str, str]],
) -> list[str]:
    current = next((i for i in parent.scope_ids if i in stays), None)
    guest = stays.get(current or "", {})
    day = f"{fixed_on:%a %d %b}"
    evidence = {
        "label": mask_text(f"Field report: {json.loads(report['payload']).get('text', '')[:140]}"),
        "source_file": "situations.json"
        if report["source_id"].startswith("rpl-")
        else "vonage_whatsapp",
        "source_id": report["source_id"],
    }
    pm_team = parent.owner.team if parent.owner.team != "unassigned" else None
    children: list[dict[str, Any]] = []
    if current:
        urgent = any(guest.get(k, "0") not in ("", "0") for k in ("children", "infants"))
        children.append(
            {
                "kind": "guest",
                "scope": "reservation",
                "scope_ids": [current],
                "title": f"{guest.get('guest_name', 'Guest')}: no fix until {day}, offer a move",
                "team": _team(people, "compensation", parent.city) or pm_team,
                "priority": "urgent" if urgent else "high",
                "steps": [
                    "Offer a move to another flat (or a hotel) for the nights until the fix",
                    "Agree compensation for the nights without heating",
                    f"Tell the guest the repair date ({day})",
                ],
            }
        )
    children.append(
        {
            "kind": "unit",
            "scope": "unit",
            "scope_ids": [unit],
            "title": f"Repair in the flat on {day}",
            "team": _team(people, "property management", parent.city) or pm_team,
            "priority": "high",
            "steps": [f"Book the repair for {day} and confirm the part", "Report when it works"],
        }
    )
    today = t.astimezone(BERLIN).date()
    latest = (fixed_on + timedelta(NEXT_GUEST_DAYS)).isoformat()
    upcoming = sorted(
        (s.get("arrival", ""), rid)
        for rid, s in stays.items()
        if s.get("unit") == unit
        and rid != current
        and s.get("state") not in ("cancelled", "canceled", "completed")
        and today.isoformat() < s.get("arrival", "") <= latest
    )
    if upcoming:
        arrival, nxt = upcoming[0]
        name = stays[nxt].get("guest_name", "Next guest")
        children.append(
            {
                "kind": "next_guest",
                "scope": "reservation",
                "scope_ids": [nxt],
                "title": f"{name} arrives {arrival}: flat may not be fixed",
                "team": _team(people, "relocation", parent.city) or pm_team,
                "priority": "medium",
                "steps": [f"Confirm the repair before {arrival} or move {name} to another flat"],
            }
        )

    rows: list[CaseEvent] = []

    def add(case_id: str, type_: str, data: dict[str, Any]) -> None:
        rows.append(
            CaseEvent(
                case_id=case_id, ts=t, seq=store.next_seq(), type=type_, data=data, actor=ENGINE
            )
        )

    ids = []
    base = opened_data(parent)
    for child in children:
        cid = case_id_for(f"split:{child['kind']}", [parent.case_id])
        ids.append(cid)
        add(
            cid,
            "opened",
            {
                "rule": f"split:{child['kind']}",
                "title": mask_text(child["title"]),
                "lane": "below" if child["kind"] == "next_guest" else parent.lane,
                "scope": child["scope"],
                "scope_ids": child["scope_ids"],
                "parent_id": parent.case_id,
                "unit_id": None,
                "card_id": None,
                "city": parent.city,
                "building_id": parent.building_id,
                "steps": [
                    {"id": f"s{i}", "text": s, "owner": None, "state": "todo"}
                    for i, s in enumerate(child["steps"], start=1)
                ],
                "guest_line": None,
                "escalate_at": None,
                "evidence": [evidence, *base.get("evidence", [])[:2]],
            },
        )
        add(cid, "assigned", {"team": child["team"] or "unassigned", "person": None})
        add(
            cid,
            "prioritised",
            {
                "priority": child["priority"],
                "due_at": due_at(child["priority"], t).isoformat(),
                "why": f"fix on {day}",
            },
        )
    add(parent.case_id, "split", {"child_ids": ids, "fix_date": fixed_on.isoformat()})
    store.insert_case_events(rows)
    return [parent.case_id, *ids]
