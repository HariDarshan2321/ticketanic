import httpx
import pytest

from app.integrations import gradium
from app.integrations.gradium import Flush, Partial, TurnDetector, TurnEnd
from app.settings import get_settings


def _step(prob: float) -> dict:
    return {
        "type": "step",
        "vad": [
            {"horizon_s": 0.5, "inactivity_prob": 0.1},
            {"horizon_s": 2.0, "inactivity_prob": prob},
        ],
    }


def test_turn_detector_partials_then_flush_then_turn_end():
    d = TurnDetector()
    assert d.feed({"type": "text", "text": "Any news?", "start_s": 0.1}) == [Partial("Any news?")]
    assert d.feed({"type": "text", "text": "It is getting colder.", "start_s": 0.9}) == [
        Partial("Any news? It is getting colder.")
    ]
    assert d.feed(_step(0.9)) == []
    assert d.feed(_step(0.9)) == []
    assert d.feed(_step(0.9)) == [Flush(1)]
    assert d.feed(_step(0.9)) == []
    assert d.feed({"type": "flushed", "flush_id": 1}) == [
        TurnEnd("Any news? It is getting colder.")
    ]
    assert d.transcript == ""


def test_turn_detector_speech_resets_quiet_count():
    d = TurnDetector()
    d.feed({"type": "text", "text": "Hello"})
    d.feed(_step(0.9))
    d.feed(_step(0.9))
    d.feed(_step(0.1))
    assert d.feed(_step(0.9)) == []


def test_turn_detector_ignores_silence_without_words():
    d = TurnDetector()
    assert [d.feed(_step(0.99)) for _ in range(5)] == [[]] * 5


def test_stt_language_falls_back_to_auto_detect():
    assert gradium.stt_language("de") == "de"
    assert gradium.stt_language("pl") == "any"
    assert gradium.stt_language(None) == "any"


def test_token_is_mock_without_key(client, monkeypatch):
    monkeypatch.setenv("GRADIUM_API_KEY", "")
    get_settings.cache_clear()
    body = client.get("/voice/token").json()
    assert body["token"].startswith(gradium.MOCK_TOKEN_PREFIX)
    assert body["mocked"] is True
    assert body["stt_url"] == "wss://api.gradium.ai/api/speech/asr"
    get_settings.cache_clear()


@pytest.mark.anyio
async def test_stt_session_not_open_raises_runtime_error():
    session = gradium.SttSession("en")
    with pytest.raises(RuntimeError, match="not open"):
        await session.send_audio(b"\x00\x00")
    with pytest.raises(RuntimeError, match="not open"):
        await anext(session.messages())


@pytest.mark.anyio
async def test_token_calls_gradium_with_server_key(monkeypatch):
    monkeypatch.setenv("GRADIUM_API_KEY", "server-secret")
    get_settings.cache_clear()
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["key"] = request.headers["x-api-key"]
        return httpx.Response(200, json={"token": "tok-1", "expires_at": "2026-11-28T12:00:00Z"})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        gradium.httpx,
        "AsyncClient",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    token = await gradium.mint_browser_token()
    assert token.token == "tok-1"
    assert token.mocked is False
    assert seen == {"url": "https://api.gradium.ai/api/api-keys/token", "key": "server-secret"}
    get_settings.cache_clear()


def test_dev_test_page_is_served_outside_openapi(client):
    response = client.get("/voice/test")
    assert response.status_code == 200
    assert "/live/" in response.text
    assert "/voice/test" not in client.get("/openapi.json").json()["paths"]
