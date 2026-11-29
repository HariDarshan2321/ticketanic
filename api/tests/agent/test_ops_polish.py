import asyncio
import json
from types import SimpleNamespace

import pytest

from app.agent import ops, ops_drafts, ops_names, ops_tools
from app.agent.ops import OpsAssistant, ScriptedOpsLLM, conversation
from app.agent.ops_tools import OpsTools
from app.agent.ops_ui import compact_citations
from app.auth.staff import staff_user
from app.contracts import OpsSource, OpsTurnResponse
from app.routers import ops as ops_router

HEATING = "c-3b9f04e1d2a7"
ROUTER = "c-a41c7f8e0b52"
ROUTER_UNIT = "unt-467bd4d4d64f"

CLEANING = {
    "jobId": 900001,
    "unitResourceId": ROUTER_UNIT,
    "name": "Departure clean Kanalblick Work and Stay",
    "department": "housekeeping",
    "status": "finished",
    "statusName": "Finished",
    "scheduledDate": "2026-11-14",
    "scheduledTime": "11:30",
    "finishedAt": "2026-11-14T15:35:00+01:00",
    "assignees": ["Ana Popescu"],
    "notes": None,
}


class SpyLLM(ScriptedOpsLLM):
    def __init__(self, reply: str | None = None) -> None:
        self.calls = 0
        self.reply = reply

    async def step(self, steps, system=ops.SYSTEM):
        self.calls += 1
        out = await super().step(steps, system)
        if self.reply is not None and out[0]["type"] == "model_output":
            return [ops._text(self.reply)]
        return out


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    ops_tools.reset_fixture_state()
    ops.reset_conversations()
    # Pin to the bundled fixtures: a real data pack on disk must not change these results.
    monkeypatch.setattr(ops_names, "_pack", lambda: {})
    real = ops_names.records

    def records():
        merged = real()
        merged["cleaning_and_repairs.json"] = {
            **merged["cleaning_and_repairs.json"],
            "900001": CLEANING,
        }
        return merged

    monkeypatch.setattr(ops_names, "records", records)
    yield
    ops.reset_conversations()


def _turn(llm, text, case_id=None, convo=None):
    convo = convo or conversation(staff_user(), None)
    return asyncio.run(OpsAssistant(llm).turn(convo, text, None, case_id)), convo


def test_reply_shows_names_not_ids():
    llm = SpyLLM("It is `c-a41c7f8e0b52`, owned by guest_comm_de_at, in `bld-51c890fc63a9`. [1]")
    out, _ = _turn(llm, f"open case {ROUTER}")
    assert "c-a41c" not in out.reply and "bld-" not in out.reply
    assert "guest_comm" not in out.reply and "Guest Communication" in out.reply
    assert ROUTER in out.case_ids


def test_get_case_result_carries_display_names():
    tools = OpsTools(staff_user())
    tools.seen.add(ROUTER)
    data = json.loads(tools.get_case(ROUTER).result)
    assert data["team"] == "Guest Communication"
    assert data["unit"] == "Kanalblick Work and Stay"
    assert data["property"] == "Kanalblick" and "Berlin" in data["address"]


def test_citations_only_cited_sources_in_citation_order():
    src = [OpsSource(n=i, kind="case", ref=f"r{i}", label=f"L{i}") for i in range(1, 15)]
    text, kept = compact_citations("A [12][11] then [11, 5].", src)
    assert text == "A [1][2] then [2][3]."
    assert [s.ref for s in kept] == ["r12", "r11", "r5"] and [s.n for s in kept] == [1, 2, 3]


def test_sources_panel_lists_only_cited_and_counts_searched():
    out, _ = _turn(SpyLLM(), "list urgent cases")
    assert out.searched_cases >= 1
    assert len(out.sources) == 1 and out.sources[0].n == 1


def test_unit_history_answers_cleaning_question_with_dates_and_citation():
    tools = OpsTools(staff_user())
    tools.seen.add(ROUTER)
    data = json.loads(tools.get_unit_history(ROUTER, ["cleaning"]).result)
    assert [j["date"] for j in data["jobs"]] == ["2026-11-14"] and data["jobs"][0]["src"]
    _, convo = _turn(SpyLLM(), f"open case {ROUTER}")
    out, _ = _turn(SpyLLM(), "was the cleaning done before", convo=convo)
    assert "2026-11-14" in out.reply and "Ana Popescu" in out.reply
    assert out.sources and out.sources[0].ref == "cleaning_and_repairs.json/900001"
    assert "get_unit_history" in [c.name for c in out.tool_calls]


def test_unit_history_says_so_when_no_records():
    tools = OpsTools(staff_user())
    data = json.loads(tools.get_unit_history("unt-04d1cfc2733a", ["cleaning"]).result)
    assert data["jobs"] == [] and "No cleaning" in data["note"]


def test_no_card_is_stated_and_draft_offered(tmp_path, monkeypatch):
    (tmp_path / "heating_failure.yaml").write_text(
        "id: heating_failure\nowner_team: property_management_de\nsteps:\n  - call the technician\n"
    )
    monkeypatch.setattr(ops_drafts, "DRAFTS_DIR", tmp_path)
    out, convo = _turn(SpyLLM(), f"open case {HEATING}")
    assert "No active card matched" in out.reply
    assert "draft card exists" in out.reply and "needs approval" in out.reply
    shown, _ = _turn(SpyLLM(), "show it", convo=convo)
    assert "call the technician" in shown.reply and "not approved" in shown.reply


def test_no_card_without_draft_just_says_why(tmp_path, monkeypatch):
    monkeypatch.setattr(ops_drafts, "DRAFTS_DIR", tmp_path)
    out, _ = _turn(SpyLLM(), f"open case {HEATING}")
    assert "No active card matched" in out.reply and "draft" not in out.reply.lower()


# --- barge-in ---------------------------------------------------------------------------------
class FakeWS:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send_json(self, message: dict) -> None:
        self.sent.append(message)


class SlowAssistant:
    def __init__(self, delay: float = 0.05) -> None:
        self.delay = delay
        self.trimmed: list[str] = []

    async def turn(self, convo, text, confirm, case_id, emit):
        await asyncio.sleep(self.delay)
        await emit("tool", {"name": "list_cases", "label": "x", "ok": True})
        return OpsTurnResponse(
            conversation_id=convo.id, reply="One. Two.", tool_calls=[], latency_ms=1
        )

    def trim_heard(self, convo, heard):
        self.trimmed.append(heard)

    def end(self, convo):
        return None


def _session(assistant, tts=False):
    return ops_router.OpsLiveSession(FakeWS(), staff_user(), assistant, tts)


async def _drain(session):
    if session._turn:
        await asyncio.gather(session._turn, return_exceptions=True)


def test_cancel_stops_further_messages_for_the_turn():
    async def go():
        s = _session(SlowAssistant())
        s.start("hello", None)
        old = s.turn_id
        await asyncio.sleep(0.01)
        assert await s.interrupt() is True
        await asyncio.sleep(0.1)
        await _drain(s)
        types = [m["type"] for m in s.ws.sent]
        assert types == ["cancelled"]
        await s.send_turn(old, type="audio", audio="AAAA")
        assert [m["type"] for m in s.ws.sent] == ["cancelled"]

    asyncio.run(go())


def test_no_late_audio_after_cancel(monkeypatch):
    async def synth(sentences, lang):
        for _ in range(50):
            await asyncio.sleep(0.01)
            yield SimpleNamespace(audio_b64="QQ==", sample_rate=16000)

    monkeypatch.setattr(ops_router.gradium, "synthesize", synth)

    async def go():
        s = _session(SlowAssistant(0.0), tts=True)
        s.start("hello", None)
        await asyncio.sleep(0.1)
        before = sum(m["type"] == "audio" for m in s.ws.sent)
        assert before > 0
        await s.interrupt("One.")
        n = len(s.ws.sent)
        await asyncio.sleep(0.15)
        assert len(s.ws.sent) == n
        assert s.ws.sent[-1]["type"] == "cancelled"
        assert s.assistant.trimmed == ["One."]

    asyncio.run(go())


def test_stop_utterance_makes_no_llm_call():
    llm = SpyLLM()
    out, _ = _turn(llm, "Stop!")
    assert llm.calls == 0 and out.reply == "Okay."


def test_stop_over_websocket_interrupts_without_starting_a_turn():
    async def go():
        s = _session(SlowAssistant())
        s.start("hello", None)
        await asyncio.sleep(0.01)
        await ops_router._on_text(s, json.dumps({"type": "transcript_final", "text": "Warte"}))
        await asyncio.sleep(0.1)
        assert [m["type"] for m in s.ws.sent] == ["cancelled"]

    asyncio.run(go())


def test_history_keeps_only_the_heard_part():
    convo = conversation(staff_user(), None)
    out, _ = _turn(SpyLLM("First sentence. Second sentence."), "hi there", convo=convo)
    assert out.reply == "First sentence. Second sentence."
    OpsAssistant.trim_heard(convo, "First sentence.")
    last = [s for s in convo.steps if s["type"] == "model_output"][-1]
    assert last["content"][0]["text"] == "First sentence. (interrupted)"


def test_cancelled_planning_rolls_back_history():
    class Hang(ScriptedOpsLLM):
        async def step(self, steps, system=ops.SYSTEM):
            await asyncio.sleep(5)

    async def go():
        convo = conversation(staff_user(), None)
        task = asyncio.create_task(OpsAssistant(Hang()).turn(convo, "list cases", None, None))
        await asyncio.sleep(0.02)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert convo.steps == [] and convo.user_texts == []

    asyncio.run(go())


def test_confirmed_write_is_never_cancelled():
    async def go():
        s = _session(SlowAssistant(0.05))
        s.convo.writing = True
        s.start("yes", True)
        await s.interrupt()
        await _drain(s)
        assert "turn" in [m["type"] for m in s.ws.sent]
        assert "cancelled" not in [m["type"] for m in s.ws.sent]

    asyncio.run(go())
