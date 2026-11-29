import json
from datetime import datetime, timedelta

import pytest

from app.agent import ops_names
from app.agent.context import FixtureContextProvider
from app.agent.copilot import Copilot
from app.agent.guest import AgentSentence, GuestAgent, TurnResult, system_prompt
from app.agent.llm import MockLLM
from app.agent.ops_tools import OpsTools
from app.agent.property_memory import (
    build_memory,
    category_of,
    guest_view,
    relevant,
    reset_cache,
    sanitise,
    staff_tip_text,
)
from app.contracts import CaseEvent
from app.contracts.common import BERLIN
from app.engine.cases import fold
from app.engine.fixture_state import FixtureState
from tests.agent.test_ops_polish import staff_user

ANNA = "rsv-3eeb36b503f1"
NOW = datetime(2026, 11, 27, 20, 0, tzinfo=BERLIN)


@pytest.fixture(autouse=True)
def _fresh_cache(monkeypatch):
    monkeypatch.setattr(ops_names, "_pack", lambda: {})
    reset_cache()


def _provider(**kw):
    kw.setdefault("now", lambda: NOW)
    return FixtureContextProvider(**kw)


def _job(job_id, name, finished, who="Haustechnik Kowalczyk", notes="Fixed."):
    return {
        "jobId": job_id,
        "unitResourceId": "unt-x",
        "name": name,
        "department": "maintenance",
        "status": "finished",
        "scheduledDate": finished[:10],
        "scheduledTime": "08:00",
        "finishedAt": finished,
        "assignees": [who],
        "notes": notes,
    }


async def _say(agent, text):
    spoken, result = [], None
    async for out in agent.turn(text):
        if isinstance(out, AgentSentence):
            spoken.append(out.text)
        elif isinstance(out, TurnResult):
            result = out
    return spoken, result


@pytest.mark.anyio
async def test_memory_has_past_fix_with_who_and_duration():
    ctx = await _provider().load(ANNA)
    item = next(i for i in ctx.memory.items if i.category == "heating")
    assert (item.by, item.by_role, item.minutes) == ("Haustechnik Kowalczyk", "Technician", 260)
    assert item.source_id == "31360996"


@pytest.mark.anyio
async def test_future_jobs_are_not_known_yet():
    early = datetime(2026, 11, 1, tzinfo=BERLIN)
    ctx = await _provider(now=lambda: early).load(ANNA)
    assert ctx.memory.items == []


def test_recurring_fault_needs_two_in_window():
    src = {
        "cleaning_and_repairs.json": {
            "1": _job(1, "Boiler error F.28", "2026-11-02T10:00:00+01:00"),
            "2": _job(2, "No heating, boiler", "2026-11-20T10:00:00+01:00"),
            "3": _job(3, "Router replaced", "2026-11-21T10:00:00+01:00"),
        }
    }
    mem = build_memory(src, [], "unt-x", None, NOW)
    rec = mem.recurrence("heating")
    assert rec and rec.count == 2 and rec.window_days == 30
    assert mem.recurrence("wifi") is None
    later = build_memory(src, [], "unt-x", None, NOW + timedelta(days=60))
    assert later.recurrence("heating").window_days == 90


def test_guest_view_hides_names_money_and_phones():
    src = {
        "cleaning_and_repairs.json": {
            "1": _job(
                1,
                "No heating",
                "2026-11-12T10:00:00+01:00",
                notes="Cleaned electrode, 180 EUR, call +49 30 1234567.",
            ),
        },
        "people.json": {"p": {"name": "Haustechnik Kowalczyk", "type": "Technician"}},
    }
    mem = build_memory(src, [], "unt-x", None, NOW)
    blob = json.dumps(guest_view(relevant(mem, "the heating is cold")))
    assert "Kowalczyk" not in blob and "180" not in blob and "1234567" not in blob
    assert "our technician" in blob and "12 Nov" in blob
    assert sanitise("Part ordered") == "Part ordered"


def test_category_of_other_languages():
    assert category_of("Die Heizung ist kaputt") == "heating"
    assert category_of("nothing relevant") is None


@pytest.mark.anyio
async def test_prompt_carries_same_category_slice_only():
    ctx = await _provider().load(ANNA)
    heating = system_prompt(ctx, "en", guest_text="the heating is cold again")
    wifi = system_prompt(ctx, "en", guest_text="the wifi is slow")
    jobs = heating.split('"earlier_jobs_same_issue":')[1]
    assert "12 Nov" in jobs and "Kowalczyk" not in jobs
    assert "12 Nov" not in wifi


@pytest.mark.anyio
async def test_repeat_fault_mentions_fix_date_and_hands_to_property_management():
    provider = _provider(cases=[])
    agent = GuestAgent(ANNA, provider, llm=MockLLM(lambda _: "unused"), clock=lambda: NOW)
    spoken, result = await _say(agent, "The heating is not working again.")
    text = " ".join(spoken)
    assert "12 Nov" in text and "Our technician" in text and "Kowalczyk" not in text
    assert result.handover and "repeat_fault" in result.flags
    opened = next(e for e in provider.case_events if e.type == "opened")
    assert any(ev["source_id"] == "31360996" for ev in opened.data["evidence"])
    assigned = next(e for e in provider.case_events if e.type == "assigned")
    assert assigned.data["team"] == "property_management_de"


@pytest.mark.anyio
async def test_no_history_no_invented_history():
    provider = _provider(cases=[])
    agent = GuestAgent(ANNA, provider, llm=MockLLM(lambda _: "HANDOVER: x"), clock=lambda: NOW)
    spoken, result = await _say(agent, "The wifi is broken again.")
    assert "repeat_fault" not in result.flags
    assert not any(w in " ".join(spoken).lower() for w in ("fixed", "technician", "last time"))


@pytest.mark.anyio
async def test_copilot_history_tip_names_last_fix():
    tips = await Copilot(ANNA, _provider(), agent_language="en").tips("It is cold again")
    tip = next(t for t in tips if t.text.startswith("History:"))
    assert "Last fixed by Haustechnik Kowalczyk on 12 Nov" in tip.text
    assert tip.evidence[0].source_id == "31360996"


def test_staff_tip_adds_replacement_hint_when_repeating():
    src = {
        "cleaning_and_repairs.json": {
            "1": _job(1, "Boiler error", "2026-11-10T10:00:00+01:00"),
            "2": _job(2, "No heating", "2026-11-20T10:00:00+01:00"),
        }
    }
    text = staff_tip_text(build_memory(src, [], "unt-x", None, NOW), "heating")
    assert "Same fault 2x in 30 days: consider replacement" in text


@pytest.mark.anyio
async def test_closed_case_joins_memory_without_extra_write():
    state = FixtureState()
    before = await _provider(state=state).load(ANNA)
    assert not any(i.kind == "case" for i in before.memory.items)
    case = next(c for c in state.cases() if ANNA in c.scope_ids)
    state.close(case.case_id, "Boiler reset worked, guest confirmed", "closed")
    after = await _provider(state=state, now=lambda: datetime.now(BERLIN)).load(ANNA)
    closed = [i for i in after.memory.items if i.kind == "case"]
    assert closed and closed[0].source_id == case.case_id
    assert "Boiler reset worked" in closed[0].outcome


def test_closed_building_case_is_remembered_with_minutes_to_close():
    opened = {
        "case_id": "c-1",
        "ts": NOW - timedelta(hours=3),
        "seq": 1,
        "type": "opened",
        "actor": "engine",
        "data": {
            "title": "Lift broken",
            "scope": "building",
            "scope_ids": ["bld-1"],
            "building_id": "bld-1",
            "steps": [],
        },
    }
    closed = {
        **opened,
        "ts": NOW,
        "seq": 2,
        "type": "closed",
        "data": {"reason": "Lift repaired", "close_as": "closed"},
    }
    case = fold([CaseEvent(**opened), CaseEvent(**closed)])
    mem = build_memory({}, [case], None, "bld-1", NOW)
    assert mem.items[0].scope == "building" and mem.items[0].minutes == 180


def test_unit_history_tool_returns_memory_with_sources():
    tools = OpsTools(staff_user())
    data = json.loads(tools.get_unit_history("unt-467bd4d4d64f").result)
    row = next(r for r in data["memory"]["items"] if r["kind"] == "job")
    assert row["by"] == "ElektroBlitz Berlin" and row["src"] and row["minutes"] == 90
