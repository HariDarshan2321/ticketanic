import asyncio

import pytest

from app.agent.llm import GeminiLLM, LLMRequest, MockLLM, Turn, default_llm
from app.extract.gemini import GeminiMode, get_gemini
from app.settings import get_settings


@pytest.fixture(autouse=True)
def _reset():
    yield
    get_settings.cache_clear()
    get_gemini.cache_clear()


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    async def stream_text(self, prompt: str, *, key: str, system: str | None = None):
        self.calls.append({"prompt": prompt, "key": key, "system": system})
        for chunk in ("Hi ", "Anna."):
            yield chunk


def test_gemini_adapter_passes_prompt_system_and_key():
    fake = FakeClient()
    llm = GeminiLLM(fake)  # type: ignore[arg-type]
    request = LLMRequest(system="rules", history=[Turn("guest", "Door is stuck")])

    async def collect() -> list[str]:
        return [c async for c in llm.stream(request)]

    assert asyncio.run(collect()) == ["Hi ", "Anna."]
    assert fake.calls == [
        {"prompt": "GUEST: Door is stuck\nAGENT:", "key": "agent/live", "system": "rules"}
    ]


def test_default_llm_is_grounded_mock_offline(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    get_gemini.cache_clear()
    assert isinstance(default_llm(), MockLLM)


def test_default_llm_is_gemini_with_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("FALLBACK", "false")
    monkeypatch.setenv("GEMINI_FALLBACK", "false")
    monkeypatch.setenv("GEMINI_MOCK", "false")
    get_settings.cache_clear()
    get_gemini.cache_clear()
    assert get_gemini().mode is GeminiMode.LIVE
    assert isinstance(default_llm(), GeminiLLM)
