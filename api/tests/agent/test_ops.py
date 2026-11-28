import asyncio
import json
import os
import time

import pytest
from starlette.websockets import WebSocketDisconnect

from app.agent import ops, ops_tools
from app.agent.ops import OpsAssistant, ScriptedOpsLLM, conversation, guard_reply
from app.agent.ops_tools import OpsTools
from app.auth import session
from app.auth.staff import staff_user
from app.contracts import SessionUser

URGENT = "c-3b9f04e1d2a7"


@pytest.fixture(autouse=True)
def fresh():
    ops_tools.reset_fixture_state()
    ops.reset_conversations()
    yield
    ops_tools.reset_fixture_state()
    ops.reset_conversations()


def _post(client, **body):
    r = client.post("/ops/assistant", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _events(type_: str):
    return [e for e in ops_tools.find_case(URGENT).history if e.type == type_]


def test_rest_needs_session(anon):
    assert anon.post("/ops/assistant", json={"text": "list cases"}).status_code == 401


@pytest.mark.parametrize("query", ["", "?ticket=bad.sig"])
def test_ws_needs_ticket(anon, query):
    with (
        pytest.raises(WebSocketDisconnect) as exc,
        anon.websocket_connect(f"/ops/assistant/live{query}"),
    ):
        pass
    assert exc.value.code == 1008


def test_list_cases_marks_ids_seen():
    tools = OpsTools(staff_user())
    data = json.loads(tools.list_cases(priority="urgent").result)
    assert data["count"] >= 1 and URGENT in tools.seen


def test_who_is_on_call_weekend():
    assert "Sophie Wendt" in OpsTools(staff_user()).who_is_on_call("property_management").result


def test_write_without_confirm_not_executed(client):
    first = _post(client, text=f"dispatch {URGENT}", case_id=URGENT)
    assert first["pending"]["tool"] == "dispatch"
    assert "Say yes to confirm" in first["reply"]
    assert not _events("dispatched")
    _post(client, text="list urgent cases", conversation_id=first["conversation_id"])
    assert not _events("dispatched")


def test_confirm_executes_with_actor(client):
    first = _post(client, text=f"dispatch {URGENT}", case_id=URGENT)
    done = _post(client, text="yes", conversation_id=first["conversation_id"])
    assert done["pending"] is None
    assert done["tool_calls"][0]["write"] and done["tool_calls"][0]["ok"]
    assert _events("dispatched")[-1].actor == f"{staff_user().name} via ops assistant"


def test_cancel_button(client):
    first = _post(client, text=f"escalate {URGENT}", case_id=URGENT)
    out = _post(client, confirm=False, conversation_id=first["conversation_id"])
    assert "cancelled" in out["reply"].lower()
    assert not _events("escalated")


def test_unseen_case_id_refused():
    with pytest.raises(ops_tools.ToolError):
        OpsTools(staff_user()).plan("dispatch", {"case_id": URGENT})


def test_guard_drops_invented_ids_and_codes():
    text = guard_reply(f"Case c-deadbeef0000 has door code 4711#. See {URGENT}", {URGENT})
    assert "c-deadbeef0000" not in text and "4711" not in text and URGENT in text


class _LeakyLLM:
    async def step(self, steps):
        return [ops._text("The keybox code is 1234 for c-0000000000aa")]


def test_reply_never_leaks_codes():
    convo = conversation(SessionUser(name="Mia", role="staff"), None)
    out = asyncio.run(OpsAssistant(_LeakyLLM()).turn(convo, "what is the code?"))
    assert "1234" not in out.reply and "c-0000000000aa" not in out.reply


def test_tool_error_is_a_sentence():
    convo = conversation(staff_user(), None)
    out = asyncio.run(OpsAssistant(ScriptedOpsLLM()).turn(convo, "open c-ffffffffffff"))
    assert out.tool_calls[0].ok is False
    assert "Traceback" not in out.reply


def test_ws_text_turn(anon):
    ticket = session.live_ticket(staff_user())
    with anon.websocket_connect(f"/ops/assistant/live?ticket={ticket}") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_text(json.dumps({"type": "text", "text": "list urgent cases"}))
        msg = ws.receive_json()
        assert msg["type"] == "turn" and URGENT in msg["turn"]["case_ids"]


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("OPS_LIVE"), reason="OPS_LIVE=1 runs the Gemini check")
def test_live_gemini_turn():
    convo = conversation(staff_user(), None)
    assistant = OpsAssistant(ops.GeminiOpsLLM(os.environ.get("OPS_MODEL")))
    t0 = time.perf_counter()
    out = asyncio.run(assistant.turn(convo, "Which urgent cases are open?"))
    print("list_ms", round((time.perf_counter() - t0) * 1000), out.reply, out.tool_calls)
    assert any(c.name == "list_cases" for c in out.tool_calls)
    t0 = time.perf_counter()
    out = asyncio.run(assistant.turn(convo, f"Dispatch the owner for {URGENT}"))
    print("dispatch_ms", round((time.perf_counter() - t0) * 1000), out.reply, out.pending)
    assert out.pending is not None
    assert not _events("dispatched")
