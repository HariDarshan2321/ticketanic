import os

import pytest

from app.extract.gemini import GeminiClient, GeminiSettings


@pytest.fixture
def recorded() -> GeminiClient:
    return GeminiClient(GeminiSettings(fallback=True))


@pytest.fixture
def live() -> GeminiClient:
    if not os.environ.get("GEMINI_API_KEY"):
        pytest.skip("GEMINI_API_KEY not set")
    return GeminiClient(GeminiSettings(fallback=False, mock=False, use_cache=False))
