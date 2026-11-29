import json
from collections.abc import AsyncIterator

import pytest

from app.auth import guest_link, session
from app.auth.staff import staff_user
from app.integrations import gradium
from app.integrations.gradium import AudioChunk
from app.settings import get_settings

ANNA = "rsv-3eeb36b503f1"


@pytest.fixture(autouse=True)
def mock_mode(monkeypatch):
    monkeypatch.setenv("GRADIUM_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _until(ws, kind: str, limit: int = 30) -> tuple[dict, list[dict]]:
    seen = []
    for _ in range(limit):
        msg = ws.receive_json()
        seen.append(msg)
        if msg["type"] == kind:
            return msg, seen
    raise AssertionError(f"no {kind} in {seen}")


def _say(ws, kind: str, text: str) -> None:
    ws.send_text(json.dumps({"type": kind, "text": text}))


def test_auto_mode_answers_anna_with_the_next_step(client):
    with client.websocket_connect(f"/live/{ANNA}?token={_guest()}") as ws:
        assert ws.receive_json() == {"type": "mode", "mode": "auto"}
        _say(ws, "transcript_partial", "Any news?")
        assert ws.receive_json() == {"type": "transcript_partial", "text": "Any news?"}
        _say(ws, "transcript_final", "Any news? It is getting colder.")
        assert ws.receive_json()["type"] == "transcript"
        first, _ = _until(ws, "agent_text")
        assert first["text"].startswith("Hi Anna")
        assert isinstance(first["latency_ms"], int)
        reply, seen = _until(ws, "agent_reply")
        assert "Kowalczyk" in reply["text"]
        assert not any(m["type"] in ("handover", "agent_audio") for m in seen)


def _guest() -> str:
    return guest_link.sign(ANNA, 4_102_444_800)


def _ticket() -> str:
    return session.live_ticket(staff_user())


def test_hotel_request_hands_over_and_switches_to_assist_with_tips(client):
    with client.websocket_connect(f"/live/{ANNA}?ticket={_ticket()}") as ws:
        ws.receive_json()
        _say(ws, "transcript_final", "It is freezing. Can you book us a hotel?")
        handover, _ = _until(ws, "handover")
        assert "hotel" in handover["text"]
        assert ws.receive_json() == {"type": "mode", "mode": "assist"}
        tip, _ = _until(ws, "tip")
        assert tip["tip"]["kind"] in {"fact", "warning", "card", "lookup", "next_sentence"}


def test_assist_mode_streams_tips_not_answers(client):
    with client.websocket_connect(
        f"/live/{ANNA}?mode=assist&agent_lang=de&ticket={_ticket()}"
    ) as ws:
        assert ws.receive_json()["mode"] == "assist"
        _say(ws, "transcript_final", "It is so cold and my son is two")
        _, seen = _until(ws, "tip")
        tips = [ws.receive_json() for _ in range(3)]
        kinds = {m["tip"]["kind"] for m in [*seen, *tips] if m["type"] == "tip"}
        assert "fact" in kinds
        assert not any(m["type"] == "agent_text" for m in seen)


def test_mode_switch_message(client):
    with client.websocket_connect(f"/live/{ANNA}?ticket={_ticket()}") as ws:
        ws.receive_json()
        ws.send_text(json.dumps({"type": "set_mode", "mode": "assist"}))
        assert ws.receive_json() == {"type": "mode", "mode": "assist"}


def test_audio_without_key_reports_once(client):
    with client.websocket_connect(f"/live/{ANNA}?ticket={_ticket()}") as ws:
        ws.receive_json()
        ws.send_bytes(b"\x00" * 2560)
        ws.send_bytes(b"\x00" * 2560)
        ws.send_text(json.dumps({"type": "set_mode", "mode": "assist"}))
        assert ws.receive_json()["type"] == "error"
        assert ws.receive_json()["type"] == "mode"


def test_invalid_message_gets_error(client):
    with client.websocket_connect(f"/live/{ANNA}?token={_guest()}") as ws:
        ws.receive_json()
        ws.send_text("{not json")
        assert ws.receive_json() == {"type": "error", "text": "invalid message"}


def test_server_tts_streams_agent_audio(client, monkeypatch):
    async def fake_synthesize(sentences: AsyncIterator[str], language: str):
        async for sentence in sentences:
            yield AudioChunk(audio_b64=sentence[:4], sample_rate=48000)

    monkeypatch.setattr(gradium, "synthesize", fake_synthesize)
    with client.websocket_connect(f"/live/{ANNA}?tts=server&token={_guest()}") as ws:
        ws.receive_json()
        _say(ws, "transcript_final", "Any news?")
        audio, _ = _until(ws, "agent_audio")
        assert audio["sample_rate"] == 48000
        assert isinstance(audio["latency_ms"], int)


class _FakeSocket:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send_json(self, message: dict) -> None:
        self.sent.append(message)


def test_duplicate_final_for_one_utterance_makes_one_turn():
    import asyncio

    from app.agent.context import get_context_provider
    from app.routers.live import LiveSession

    async def run() -> list[dict]:
        ws = _FakeSocket()
        live = LiveSession(ws, ANNA, get_context_provider(), "assist", "en", "de", False)  # type: ignore[arg-type]
        await live.on_final("hi")
        await live.on_final(" Hi ")
        await live.close()
        return ws.sent

    sent = asyncio.run(run())
    assert [m["text"] for m in sent if m["type"] == "transcript"] == ["hi"]


def test_stt_connect_failure_does_not_kill_the_call(monkeypatch):
    import asyncio

    from app.routers import live as live_router

    class _DeadStt:
        opened = 0

        def __init__(self, *_: object) -> None: ...

        async def __aenter__(self):
            _DeadStt.opened += 1
            raise OSError("down")

    class _Session:
        language = "en"

        def __init__(self) -> None:
            self.sent: list[dict] = []

        async def send(self, **fields: object) -> None:
            self.sent.append(fields)

    monkeypatch.setattr(gradium, "is_live", lambda: True)
    monkeypatch.setattr(gradium, "SttSession", _DeadStt)

    async def run() -> _Session:
        session = _Session()
        bridge = live_router.AudioBridge(session, "pcm_16000")  # type: ignore[arg-type]
        await bridge.feed(b"\x00" * 2560)
        await bridge.feed(b"\x00" * 2560)
        await bridge.close()
        return session

    session = asyncio.run(run())
    assert [m["type"] for m in session.sent] == ["error"]
    assert _DeadStt.opened == 1


def test_handover_ends_the_guest_call_after_the_closing_line(client):
    with client.websocket_connect(f"/live/{ANNA}?token={_guest()}") as ws:
        ws.receive_json()
        _say(ws, "transcript_final", "This is unacceptable, I want a refund")
        end, seen = _until(ws, "call_end")
        types = [m["type"] for m in seen]
        assert types.index("agent_reply") < types.index("handover") < types.index("call_end")
        assert "Goodbye" in end["text"]
