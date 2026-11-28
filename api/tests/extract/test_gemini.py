import asyncio
from types import SimpleNamespace

import httpx
import pytest
from google.genai import _interactions

from app.extract.gemini import (
    GeminiClient,
    GeminiMode,
    GeminiQuotaExceeded,
    GeminiSettings,
    GeminiUnavailable,
    load_recorded,
)
from app.extract.schemas import JobNoteFacts


class FakeInteractions:
    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = outcomes
        self.calls: list[str] = []
        self.requests: list[dict] = []

    async def create(self, *, model: str, **request: object):
        self.calls.append(model)
        self.requests.append(request)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        if request.get("stream"):
            return _events(outcome)  # type: ignore[arg-type]
        return SimpleNamespace(output_text=outcome, usage=None)


async def _events(chunks: list[str]):
    for text in chunks:
        yield SimpleNamespace(
            event_type="step.delta", delta=SimpleNamespace(type="text", text=text)
        )
    yield SimpleNamespace(
        event_type="interaction.completed", interaction=SimpleNamespace(usage=None)
    )


def _live_client(monkeypatch, outcomes: list[object]) -> tuple[GeminiClient, FakeInteractions]:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "primary-model")
    monkeypatch.setenv("FALLBACK", "false")
    from app.settings import get_settings

    get_settings.cache_clear()
    client = GeminiClient(GeminiSettings(fallback_model="backup-model", use_cache=False))
    models = FakeInteractions(outcomes)
    client._client = SimpleNamespace(aio=SimpleNamespace(interactions=models))  # type: ignore[assignment]
    return client, models


@pytest.fixture(autouse=True)
def _reset_settings():
    from app.settings import get_settings

    yield
    get_settings.cache_clear()


def _api_error(code: int) -> _interactions.APIStatusError:
    response = httpx.Response(code, request=httpx.Request("POST", "https://example.test"))
    return _interactions.APIStatusError("x", response=response, body=None)


def test_mode_is_mock_without_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    from app.settings import get_settings

    get_settings.cache_clear()
    assert GeminiClient(GeminiSettings()).mode is GeminiMode.MOCK


def test_mock_uses_task_default_when_no_recording():
    client = GeminiClient(GeminiSettings(mock=True))
    result = asyncio.run(client.generate("p", JobNoteFacts, key="job_note_facts/unknown-job"))
    assert result.what_changed == []


def test_fallback_mode_refuses_unknown_key():
    client = GeminiClient(GeminiSettings(fallback=True))
    with pytest.raises(GeminiUnavailable):
        asyncio.run(client.generate("p", JobNoteFacts, key="job_note_facts/unknown-job"))


def test_key_cannot_escape_fallback_dir():
    with pytest.raises(ValueError):
        load_recorded("../../settings")


def test_overloaded_primary_switches_to_fallback_model(monkeypatch):
    body = '{"unit": null, "what_changed": [], "fault_code": "F28", "follow_up": null}'
    client, models = _live_client(monkeypatch, [_api_error(503), body])
    result = asyncio.run(client.generate("p", JobNoteFacts, key="job_note_facts/x"))
    assert result.fault_code == "F28"
    assert models.calls == ["primary-model", "backup-model"]


def test_429_names_the_spend_cap_and_does_not_retry(monkeypatch):
    client, models = _live_client(monkeypatch, [_api_error(429)])
    with pytest.raises(GeminiQuotaExceeded, match="spend cap"):
        asyncio.run(client.generate("p", JobNoteFacts, key="job_note_facts/x"))
    assert models.calls == ["primary-model"]


def test_live_failure_replays_recording(monkeypatch):
    client, _ = _live_client(monkeypatch, [_api_error(503), "not json"])
    result = asyncio.run(client.generate("p", JobNoteFacts, key="job_note_facts/31906841"))
    assert any(c.attribute == "wifi_ssid" for c in result.what_changed)


def test_stream_text_replays_recorded_words(tmp_path, monkeypatch):
    import app.extract.gemini as gemini_module

    (tmp_path / "chat").mkdir()
    (tmp_path / "chat" / "hello.json").write_text('{"text": "Hello there, Anna."}')
    monkeypatch.setattr(gemini_module, "FALLBACK_DIR", tmp_path)

    async def collect() -> list[str]:
        client = GeminiClient(GeminiSettings(fallback=True))
        return [chunk async for chunk in client.stream_text("p", key="chat/hello")]

    assert "".join(asyncio.run(collect())) == "Hello there, Anna."


def test_structured_request_uses_interactions_response_format(monkeypatch):
    body = '{"unit": null, "what_changed": [], "fault_code": null, "follow_up": null}'
    client, models = _live_client(monkeypatch, [body])
    asyncio.run(client.generate("p", JobNoteFacts, key="job_note_facts/x", system="sys"))
    request = models.requests[0]
    assert request["response_format"]["mime_type"] == "application/json"
    assert request["response_format"]["schema"] == JobNoteFacts.model_json_schema()
    assert request["system_instruction"] == "sys"
    assert request["store"] is False


def test_live_stream_yields_text_deltas_with_low_thinking(monkeypatch):
    client, models = _live_client(monkeypatch, [["Hi ", "Anna."]])

    async def collect() -> list[str]:
        return [c async for c in client.stream_text("p", key="agent/live", system="s")]

    assert asyncio.run(collect()) == ["Hi ", "Anna."]
    assert models.requests[0]["generation_config"] == {"thinking_level": "low"}
    assert models.requests[0]["stream"] is True


def test_stream_429_names_the_spend_cap(monkeypatch):
    client, _ = _live_client(monkeypatch, [_api_error(429)])

    async def collect() -> list[str]:
        return [c async for c in client.stream_text("p", key="agent/live")]

    with pytest.raises(GeminiQuotaExceeded):
        asyncio.run(collect())
