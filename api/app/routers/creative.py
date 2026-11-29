"""Night-shift voice brief and the bot truth meter, both built only from data."""

import json
import re
from collections.abc import AsyncIterator, Iterable
from datetime import datetime, time
from functools import cache
from pathlib import Path
from typing import Annotated, Any

import yaml
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app import fixtures
from app.agent import learn
from app.agent.context import AgentContext
from app.agent.guest import check_sentence
from app.agent.kb_store import KBStore
from app.auth.session import SESSION_COOKIE, STAFF_ONLY, require_staff
from app.contracts import Case, KBFix
from app.contracts.common import BERLIN, Evidence
from app.contracts.creative import NightBrief, TruthChat, TruthMeter
from app.integrations import gradium
from app.settings import SNAPSHOT_AT, get_settings

router = APIRouter(tags=["engine"], dependencies=STAFF_ONLY)

API_DIR = Path(__file__).resolve().parents[2]
GOLDEN = API_DIR / "evals" / "golden.yaml"
EVAL_RESULTS = API_DIR.parent / "docs" / "evals" / "results.json"
_ARRIVAL = re.compile(r"(?i)arrival today about (\d{1,2}:\d{2})")
_HHMM = re.compile(r"^\d{1,2}:\d{2}$")
LATE_FROM = time(20, 0)

Store = Annotated[KBStore, Depends(learn.get_kb_store)]


# --- night brief -----------------------------------------------------------------------------


def _at(value: str | None) -> datetime:
    if value and _HHMM.match(value):
        h, m = (int(x) for x in value.split(":"))
        return SNAPSHOT_AT.replace(hour=h, minute=m)
    return datetime.fromisoformat(value).astimezone(BERLIN) if value else SNAPSHOT_AT


def _open_cases(at: datetime) -> list[Case]:
    if get_settings().use_fixtures:
        return [c for c in fixtures.cases() if c.status == "open"]
    from app.engine.cases import cases_at, masked
    from app.engine.clock import get_clock

    return [masked(c) for c in cases_at(get_clock().store, at) if c.status == "open"]


def _people() -> dict[str, dict[str, Any]]:
    return fixtures.sources().get("people.json", {})


def _late_arrivals(cases: list[Case], at: datetime) -> list[tuple[str, str, Evidence]]:
    reservations = fixtures.sources().get("reservations.json", {})
    out = []
    for case in cases:
        for ev in case.evidence:
            m = _ARRIVAL.search(ev.label)
            rsv = reservations.get(ev.source_id)
            if not m or not rsv or rsv.get("arrivalDate") != at.date().isoformat():
                continue
            hh, mm = (int(x) for x in m.group(1).split(":"))
            if time(hh, mm) >= LATE_FROM:
                guest = rsv.get("guest", {}).get("firstName") or "a guest"
                out.append(
                    (f"{guest} at {m.group(1)} in {rsv.get('listingName')}", ev.source_id, ev)
                )
    return out


def _keybox_sentence(cases: list[Case]) -> tuple[str, Evidence] | None:
    for case in cases:
        step = next((s for s in case.steps if "keybox" in s.text.lower()), None)
        if step is None:
            continue
        ev = Evidence(label=step.text, source_file="cases", source_id=case.case_id)
        if step.state == "done":
            return "The backup keybox is verified.", ev
        return (
            f"The backup keybox is not verified yet; {step.owner or 'nobody'} has to test it.",
            ev,
        )
    return None


def _on_call() -> tuple[str, Evidence] | None:
    for pid, p in _people().items():
        if "on call" in str(p.get("description", "")).lower():
            ev = Evidence(label=p["description"], source_file="people.json", source_id=pid)
            return f"On call tonight: {p['name']}.", ev
    return None


def compose_brief(at: datetime) -> NightBrief:
    cases = _open_cases(at)
    below = [c for c in cases if c.lane == "below"]
    lines: list[tuple[str, Evidence | None]] = [(f"Night brief for {at:%H:%M}.", None)]
    late = _late_arrivals(cases, at)
    if late:
        lines.append(
            ("Late arrivals tonight: " + "; ".join(t for t, _, _ in late) + ".", late[0][2])
        )
    else:
        lines.append(("No late arrivals tonight.", None))
    lines.append((f"{len(below)} open problems below the water line.", None))
    ctx = AgentContext(reservation_id="night-brief", cases=cases)
    for c in below:
        owner = c.owner.person or c.owner.team
        ev = c.evidence[0] if c.evidence else None
        options = (
            f"{c.title}. Owner {owner}. Next: {c.next_step}.",
            f"{c.title}. Owner {owner}. Next step on the radar.",
            f"Owner {owner}. Details on the radar.",
        )
        # A line the guard rejects (e.g. a model number read as a code) stays on screen only.
        lines.append((next((o for o in options if check_sentence(o, ctx).text), options[-1]), ev))
    for extra in (_keybox_sentence(cases), _on_call()):
        if extra:
            lines.append(extra)
    kept = [(s, e) for s, e in lines if check_sentence(s, ctx).text is not None]
    evidence = [e for _, e in kept if e is not None]
    sentences = [s for s, _ in kept]
    return NightBrief(
        at=at,
        text=" ".join(sentences),
        sentences=sentences,
        dropped=len(lines) - len(kept),
        evidence=evidence,
    )


@router.get("/briefs/night", response_model=NightBrief)
def night_brief(
    at: Annotated[str | None, Query(description="HH:MM on the demo day or ISO time.")] = None,
):
    return compose_brief(_at(at))


async def _audio(sentences: Iterable[str]) -> AsyncIterator[bytes]:
    async def feed() -> AsyncIterator[str]:
        for s in sentences:
            yield s

    async for chunk in gradium.synthesize(feed(), "en"):
        line = {"audio_b64": chunk.audio_b64, "sample_rate": chunk.sample_rate}
        yield (json.dumps(line) + "\n").encode()


async def night_brief_audio(request: Request) -> StreamingResponse:
    """Gradium PCM chunks as NDJSON; empty in mock mode (the client speaks the text)."""
    require_staff(request.cookies.get(SESSION_COOKIE))
    brief = compose_brief(_at(request.query_params.get("at")))
    return StreamingResponse(_audio(brief.sentences), media_type="application/x-ndjson")


# Streaming body, not JSON: kept out of OpenAPI like /voice/test, so auth is checked by hand.
router.add_route("/briefs/night/audio", night_brief_audio, methods=["GET"], include_in_schema=False)


# --- truth meter -----------------------------------------------------------------------------


@cache
def _eval_cases_by_reservation() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for case in yaml.safe_load(GOLDEN.read_text())["cases"]:
        out.setdefault(case["reservation"], []).append(case["id"])
    return out


def _eval_passed() -> dict[str, bool]:
    if not EVAL_RESULTS.exists():
        return {}
    data = json.loads(EVAL_RESULTS.read_text())
    return {r["id"]: all(r["checks"].values()) for r in data["results"]}


def _ticketanic_wrong(case_ids: list[str], passed: dict[str, bool]) -> bool | None:
    graded = [passed[c] for c in case_ids if c in passed]
    return None if not graded else not all(graded)


def build_meter(approved: list[KBFix]) -> TruthMeter:
    passed = _eval_passed()
    by_rsv = _eval_cases_by_reservation()
    fix_by_unit = {u: f.entry_id for f in approved for u in f.proposed.links}
    rows = []
    for raw in json.loads((fixtures.FIXTURE_DIR / "truth.json").read_text()):
        cases = by_rsv.get(raw["reservation_id"], [])
        contradiction = raw["contradiction"]
        rows.append(
            TruthChat(
                conversation_id=raw["conversation_id"],
                scenario=raw["scenario"],
                guest=raw["guest"],
                auto_reply=raw["auto_reply"],
                arbio_wrong=contradiction is not None,
                contradiction=Evidence(**contradiction) if contradiction else None,
                eval_cases=cases,
                ticketanic_wrong=_ticketanic_wrong(cases, passed),
                kb_fix_id=fix_by_unit.get(raw["unit_id"]),
            )
        )
    graded = [r for r in rows if r.ticketanic_wrong is not None]
    fixed = [r for r in rows if r.arbio_wrong and r.kb_fix_id]
    return TruthMeter(
        chats=len(rows),
        arbio_wrong=sum(r.arbio_wrong for r in rows),
        ticketanic_graded=len(graded),
        ticketanic_wrong=sum(bool(r.ticketanic_wrong) for r in graded) if graded else None,
        flipped_after_kb_fix=(sum(r.ticketanic_wrong is False for r in fixed) if fixed else None),
        rows=rows,
    )


@router.get("/metrics/truth", response_model=TruthMeter)
def truth_meter(store: Store):
    return build_meter(learn.list_kb_fixes(store, "approved"))
