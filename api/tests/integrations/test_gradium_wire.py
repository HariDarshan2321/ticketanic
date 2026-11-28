import json

import pytest
from websockets.asyncio.server import ServerConnection, serve

from app.integrations import gradium
from app.settings import get_settings


@pytest.fixture(autouse=True)
def live_key(monkeypatch):
    monkeypatch.setenv("GRADIUM_API_KEY", "server-secret")
    monkeypatch.setenv("FALLBACK", "false")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.mark.anyio
async def test_synthesize_speaks_the_tts_wire_protocol(monkeypatch):
    received: list[dict] = []

    async def fake_tts(conn: ServerConnection) -> None:
        assert conn.request is not None
        assert conn.request.headers["x-api-key"] == "server-secret"
        received.append(json.loads(await conn.recv()))
        await conn.send(json.dumps({"type": "ready", "sample_rate": 48000}))
        async for raw in conn:
            msg = json.loads(raw)
            received.append(msg)
            if msg["type"] == "text" and msg["text"].strip() != "<flush>":
                await conn.send(json.dumps({"type": "audio", "audio": "AAAA"}))
            if msg["type"] == "end_of_stream":
                await conn.send(json.dumps({"type": "end_of_stream"}))

    async def two_sentences():
        yield "Hi Anna."
        yield "A technician is booked."

    async with serve(fake_tts, "127.0.0.1", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        monkeypatch.setattr(gradium, "TTS_URL", f"ws://127.0.0.1:{port}")
        chunks = [c async for c in gradium.synthesize(two_sentences(), "en")]

    assert [c.sample_rate for c in chunks] == [48000, 48000]
    assert received[0] == {
        "type": "setup",
        "model_name": "default",
        "voice_id": gradium.DEFAULT_VOICE_ID,
        "output_format": "pcm",
    }
    texts = [m["text"] for m in received if m["type"] == "text"]
    assert texts == ["Hi Anna. <flush>", "A technician is booked. ", " <flush>"]
    assert received[-1] == {"type": "end_of_stream"}


@pytest.mark.anyio
async def test_stt_session_sends_language_and_base64_audio(monkeypatch):
    received: list[dict] = []

    async def fake_stt(conn: ServerConnection) -> None:
        received.append(json.loads(await conn.recv()))
        await conn.send(json.dumps({"type": "ready", "sample_rate": 16000}))
        received.append(json.loads(await conn.recv()))
        await conn.send(json.dumps({"type": "text", "text": "Hallo", "start_s": 0.0}))
        await conn.send(json.dumps({"type": "end_of_stream"}))

    async with serve(fake_stt, "127.0.0.1", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        monkeypatch.setattr(gradium, "STT_URL", f"ws://127.0.0.1:{port}")
        async with gradium.SttSession("de") as stt:
            await stt.send_audio(b"\x01\x02")
            messages = [m async for m in stt.messages()]

    assert received[0]["json_config"]["language"] == "de"
    assert received[0]["input_format"] == "pcm_16000"
    assert received[1] == {"type": "audio", "audio": "AQI="}
    assert messages == [{"type": "text", "text": "Hallo", "start_s": 0.0}]


@pytest.mark.anyio
async def test_transcribe_file_sends_opus_then_end_of_stream(monkeypatch):
    received: list[dict] = []

    async def fake_stt(conn: ServerConnection) -> None:
        received.append(json.loads(await conn.recv()))
        await conn.send(json.dumps({"type": "ready", "sample_rate": 24000}))
        async for raw in conn:
            msg = json.loads(raw)
            received.append(msg)
            if msg["type"] == "end_of_stream":
                await conn.send(json.dumps({"type": "text", "text": "Batterien "}))
                await conn.send(json.dumps({"type": "text", "text": "getauscht."}))
                await conn.send(json.dumps({"type": "end_of_stream"}))

    async with serve(fake_stt, "127.0.0.1", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        monkeypatch.setattr(gradium, "STT_URL", f"ws://127.0.0.1:{port}")
        monkeypatch.setattr(gradium, "FILE_CHUNK_BYTES", 2)
        text = await gradium.transcribe_file(b"\x01\x02\x03", "de")

    assert text == "Batterien getauscht."
    assert received[0]["input_format"] == "opus"
    assert [m["type"] for m in received[1:]] == ["audio", "audio", "end_of_stream"]
