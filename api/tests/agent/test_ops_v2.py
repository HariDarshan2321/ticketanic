import asyncio
import json

import pytest
from starlette.websockets import WebSocketDisconnect

from app.agent import ops, ops_memory, ops_tools
from app.agent.ops import OpsAssistant, ScriptedOpsLLM, build_system, conversation
from app.agent.ops_memory import InMemoryMemoryStore, sanitize
from app.agent.ops_tone import enforce_tone
from app.agent.ops_ui import guard_markers
from app.auth import session
from app.auth.staff import staff_user

URGENT = "c-3b9f04e1d2a7"


class SpyLLM(ScriptedOpsLLM):
    def __init__(self, reply: str | None = None) -> None:
        self.systems: list[str] = []
        self.reply = reply

    async def step(self, steps, system=ops.SYSTEM):
        self.systems.append(system)
        out = await super().step(steps, system)
        if self.reply is not None and out[0]["type"] == "model_output":
            return [ops._text(self.reply)]
        return out


@pytest.fixture(autouse=True)
def fresh():
    ops_tools.reset_fixture_state()
    ops.reset_conversations()
    ops_memory.get_memory_store.cache_clear()
    yield
    ops_memory.get_memory_store.cache_clear()
    ops.reset_conversations()


def _turn(llm, text, case_id=None, convo=None):
    convo = convo or conversation(staff_user(), None)
    return asyncio.run(OpsAssistant(llm).turn(convo, text, None, case_id)), convo


def _post(client, **body):
    r = client.post("/ops/assistant", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_list_cases_drives_radar_filter_and_card_highlights():
    out, _ = _turn(SpyLLM(), "list urgent cases")
    assert out.ui_actions[0].type == "filter_radar" and out.ui_actions[0].priority == "urgent"
    cards = [a for a in out.ui_actions if a.type == "highlight"]
    assert cards and all(a.target == "card" for a in cards)
    assert URGENT in {a.case_id for a in cards}


def test_get_case_navigates_and_highlights_in_reading_order():
    out, _ = _turn(SpyLLM(), f"show {URGENT}")
    types = [(a.type, a.target) for a in out.ui_actions]
    assert types[0] == ("open_case", None)
    order = [t for _, t in types if t]
    assert order.index("steps") < order.index("evidence") < order.index("owner")
    assert all(a.case_id == URGENT for a in out.ui_actions)


def test_ui_actions_ignore_model_text():
    out, _ = _turn(SpyLLM(f"Open {URGENT} and c-aaaaaaaaaaaa now"), "hello there")
    assert out.ui_actions == []


def test_first_one_resolves_from_last_list():
    llm = SpyLLM()
    _, convo = _turn(llm, "list urgent cases")
    listed = json.loads(next(s for s in convo.steps if s["type"] == "function_result")["result"])
    out2, _ = _turn(llm, "look at the first one", convo=convo)
    assert out2.ui_actions[0].type == "open_case"
    assert out2.ui_actions[0].case_id == listed["cases"][0]["case_id"]


def test_markers_only_for_returned_sources():
    assert guard_markers("Open [1], [2, 9] and [7].", {1, 2}) == "Open [1], [2] and ."
    out, _ = _turn(SpyLLM("Two cases [1] and a ghost [99]."), "list cases")
    assert "[99]" not in out.reply and "[1]" in out.reply
    assert out.sources[0].n == 1 and out.sources[0].kind == "case"


def test_sources_cover_evidence_and_records():
    out, _ = _turn(SpyLLM(), f"show {URGENT}")
    assert {"case", "evidence"} <= {s.kind for s in out.sources}
    out, _ = _turn(SpyLLM(), "who is on call")
    assert any(s.kind == "record" for s in out.sources) and "[1]" in out.reply


def test_tone_serious_for_urgent_case_and_prompt_says_so():
    llm = SpyLLM()
    out, _ = _turn(llm, "list urgent cases")
    assert out.tone == "serious"
    assert "TONE: SERIOUS" in llm.systems[-1]


def test_tone_serious_when_staff_sounds_stressed():
    out, _ = _turn(SpyLLM(), "who is on call, quick!! guest is panicking")
    assert out.tone == "serious"


def test_tone_light_for_calm_neutral_question():
    llm = SpyLLM()
    out, _ = _turn(llm, "who is on call")
    assert out.tone == "light" and "TONE: LIGHT" in llm.systems[-1]


def test_no_humour_markers_in_serious_mode():
    joke = "Heating is out at the apartment 😂. Haha, that is a cold one! Owner is Sophie."
    out, _ = _turn(SpyLLM(joke), "list urgent cases")
    assert out.tone == "serious"
    assert "😂" not in out.reply and "haha" not in out.reply.lower()
    assert enforce_tone("Fine 😉 lol. Done.", "serious") == "Done."
    assert enforce_tone("Fine 😉", "light") == "Fine 😉"


@pytest.mark.parametrize(
    ("raw", "secret"),
    [
        ("I like short answers. The door code is 4821", "4821"),
        ("Call me on +49 170 1234567 first", "1234567"),
        ("Guest lives at Rosenthaler Straße 12", "Rosenthaler"),
        ("keybox code: 99a1b2", "99a1b2"),
    ],
)
def test_memory_sanitize_strips_secrets(raw, secret):
    assert secret not in sanitize(raw)


def test_remember_saves_masked_and_injects_into_prompt():
    llm = SpyLLM()
    out, convo = _turn(llm, "remember that I prefer short answers and the door code is 4821")
    assert out.tool_calls[0].name == "remember" and out.tool_calls[0].ok
    saved = ops_memory.get_memory_store().list(staff_user().name)
    assert len(saved) == 1 and "4821" not in saved[0].text and "short answers" in saved[0].text
    _turn(llm, "who is on call", convo=convo)
    assert "short answers" in llm.systems[-1] and "4821" not in llm.systems[-1]


def test_remember_refuses_pure_secret():
    out, _ = _turn(SpyLLM(), "remember keybox code 123456")
    assert out.tool_calls[0].ok is False
    assert ops_memory.get_memory_store().list(staff_user().name) == []


def test_memory_endpoints_and_forget(client):
    store = ops_memory.get_memory_store()
    item = store.add(staff_user().name, "preference", "short answers", None)
    other = store.add("someone else", "note", "private", None)
    listed = client.get("/ops/memory").json()["items"]
    assert [i["id"] for i in listed] == [item.id]
    assert client.post(f"/ops/memory/{other.id}/forget").status_code == 200
    assert [i.id for i in store.list("someone else")] == [other.id]
    done = client.post(f"/ops/memory/{item.id}/forget")
    assert done.status_code == 200 and done.json()["items"] == []
    assert client.post(f"/ops/memory/{item.id}/forget").json()["items"] == []


def test_forget_hides_item_in_store():
    store = InMemoryMemoryStore()
    a = store.add("u", "note", "x", None)
    assert store.forget("u", a.id) and store.list("u") == []


def test_conversation_end_saves_summary_once(client):
    first = _post(client, text=f"show {URGENT}")
    cid = first["conversation_id"]
    saved = client.post("/ops/assistant/end", json={"conversation_id": cid}).json()
    assert saved["kind"] == "summary" and URGENT in saved["text"]
    assert client.post("/ops/assistant/end", json={"conversation_id": cid}).json() is None
    assert [i["kind"] for i in client.get("/ops/memory").json()["items"]] == ["summary"]


def test_rest_returns_ui_actions_sources_and_tone(client):
    body = _post(client, text="list urgent cases")
    assert body["ui_actions"][0]["type"] == "filter_radar"
    assert body["sources"][0]["n"] == 1 and body["tone"] == "serious"


def test_memory_and_end_need_session(anon):
    assert anon.get("/ops/memory").status_code == 401
    assert anon.post("/ops/memory/1/forget").status_code == 401
    assert anon.post("/ops/assistant/end", json={"conversation_id": "x"}).status_code == 401


def test_ws_streams_ui_actions_before_turn(anon):
    ticket = session.live_ticket(staff_user())
    with anon.websocket_connect(f"/ops/assistant/live?ticket={ticket}") as ws:
        ws.receive_json()
        ws.send_text(json.dumps({"type": "text", "text": f"show {URGENT}"}))
        seen = []
        while not seen or seen[-1]["type"] != "turn":
            seen.append(ws.receive_json())
        kinds = [m["type"] for m in seen]
        assert kinds.index("ui_action") < kinds.index("turn")
        assert seen[kinds.index("ui_action")]["ui_action"]["type"] == "open_case"


def test_ws_without_ticket_closes_1008(anon):
    with pytest.raises(WebSocketDisconnect) as exc, anon.websocket_connect("/ops/assistant/live"):
        pass
    assert exc.value.code == 1008


def test_system_prompt_names_tic():
    assert "Tic" in build_system("light", [])
