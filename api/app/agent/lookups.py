"""Copilot lookups (A8): candidate hotels near the flat and who is on call right now."""

import asyncio
import re
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

from app import fixtures
from app.agent.context import AgentContext
from app.contracts import Evidence, LiveTip
from app.integrations import tavily

HOTEL_TTL_S = 600
_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
_DAY_RANGE = re.compile(
    r"(?i)\b(mon|tue|wed|thu|fri|sat|sun)\w*\s+to\s+(mon|tue|wed|thu|fri|sat|sun)"
)
_DAY = re.compile(r"(?i)\b(mon|tue|wed|thu|fri|sat|sun)\w*")
_HOURS = re.compile(r"(\d{2}):(\d{2})\s+to\s+(\d{2}):(\d{2})")
_HOTEL = re.compile(r"(?i)\b(hotels?|hôtel\w*|move us|another (flat|apartment)|relocat\w*)")

# Which team owns a topic; matched against the team's description.
TEAM_FOR_TOPIC = {
    "heating": "property management",
    "access": "property management",
    "wifi": "property management",
    "decision": "guest experience",
}

_hotel_cache: dict[str, tuple[float, tavily.SearchResults]] = {}


def wants_hotel(transcript: str) -> bool:
    return bool(_HOTEL.search(transcript))


async def hotel_tip(
    ctx: AgentContext, now: datetime, clock: Callable[[], float] = time.monotonic
) -> LiveTip | None:
    if not ctx.address:
        return None
    key = ctx.reservation_id
    cached = _hotel_cache.get(key)
    if cached and clock() - cached[0] < HOTEL_TTL_S:
        results = cached[1]
    else:
        results = await asyncio.to_thread(tavily.search_hotels, ctx.address)
        _hotel_cache[key] = (clock(), results)
    if not results.results:
        return None
    top = results.results[:3]
    names = ", ".join(r.title for r in top)
    suffix = " (mocked)" if results.mocked else ""
    return LiveTip(
        kind="lookup",
        text=f"Candidate hotels near {ctx.address}{suffix}: {names}. Not booked; lead approves.",
        evidence=[tavily.hotel_evidence(r) for r in top],
        ts=now,
    )


def _on_duty_score(text: str, now: datetime) -> int:
    low = text.lower()
    if "not reachable" in low:
        return -10
    score = 0
    today = _DAYS[now.weekday()]
    days: set[str] = set()
    for a, b in _DAY_RANGE.findall(text):
        i, j = _DAYS.index(a.lower()), _DAYS.index(b.lower())
        days |= {_DAYS[k % 7] for k in range(i, i + (j - i) % 7 + 1)}
    days |= {d.lower() for d in _DAY.findall(text)}
    if "weekday" in low:
        days |= set(_DAYS[:5])
    if days:
        score += 2 if today in days else -5
    minutes = now.hour * 60 + now.minute
    for h1, m1, h2, m2 in _HOURS.findall(text):
        start, end = int(h1) * 60 + int(m1), int(h2) * 60 + int(m2)
        inside = start <= minutes < end if start < end else minutes >= start or minutes < end
        score += 2 if inside else -5
    if now.strftime("%d.%m.") in text:
        score += 3
    if "on call" in low:
        score += 1
    return score


def on_call_tip(topics: list[str], now: datetime) -> LiveTip | None:
    people: dict[str, dict[str, Any]] = fixtures.sources().get("people.json", {})
    wanted = next((TEAM_FOR_TOPIC[t] for t in topics if t in TEAM_FOR_TOPIC), "guest communication")
    team = next(
        (
            p
            for p in people.values()
            if p.get("type") == "Team" and wanted in (p.get("description") or "").lower()
        ),
        None,
    )
    if team is None:
        return None
    members = [
        p for p in people.values() if p.get("parent") == team["_id"] and p.get("status") == "active"
    ]
    scored = sorted(
        (
            (_on_duty_score((p.get("attributes") or {}).get("availability") or "", now), p)
            for p in members
        ),
        key=lambda sp: -sp[0],
    )
    if not scored or scored[0][0] <= 0:
        return None
    person = scored[0][1]
    availability = (person.get("attributes") or {}).get("availability") or ""
    return LiveTip(
        kind="lookup",
        text=f"On call: {person['name']} ({person.get('description')}): {availability}",
        evidence=[
            Evidence(
                label=f"{team['name']}: {(team.get('attributes') or {}).get('availability')}",
                source_file="people.json",
                source_id=person["_id"],
            )
        ],
        ts=now,
    )
