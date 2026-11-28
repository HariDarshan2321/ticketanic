"""Opt-in checks against the real Gradium, Tavily and Vonage APIs: `pytest -m live`."""

import base64
import os
from array import array
from collections.abc import AsyncIterator

import jwt
import pytest

from app.integrations import gradium, tavily, vonage

pytestmark = pytest.mark.live

SENTENCE = "The heating in the apartment is broken."


def _need(*keys: str) -> None:
    missing = [key for key in keys if not os.environ.get(key)]
    if missing:
        pytest.skip(f"{', '.join(missing)} not set")


def _decimate_by_3(pcm: bytes) -> bytes:
    """48 kHz to 16 kHz int16 PCM; averaging each group of 3 is a crude low-pass."""
    samples = array("h", pcm[: len(pcm) - len(pcm) % 2])
    out = array("h", (sum(samples[i : i + 3]) // 3 for i in range(0, len(samples) - 2, 3)))
    return out.tobytes()


async def _one(sentence: str) -> AsyncIterator[str]:
    yield sentence


@pytest.mark.anyio
async def test_gradium_tts_then_stt_round_trip():
    _need("GRADIUM_API_KEY")
    chunks = [chunk async for chunk in gradium.synthesize(_one(SENTENCE), "en")]
    assert chunks, "TTS returned no audio"
    assert chunks[0].sample_rate == 48000
    pcm = b"".join(base64.b64decode(chunk.audio_b64) for chunk in chunks)
    text = await gradium.transcribe_file(_decimate_by_3(pcm), "en", input_format="pcm_16000")
    words = text.lower()
    assert "heating" in words or "apartment" in words, text


@pytest.mark.anyio
async def test_gradium_browser_token_is_real():
    _need("GRADIUM_API_KEY")
    token = await gradium.mint_browser_token()
    assert not token.mocked
    assert token.token and not token.token.startswith(gradium.MOCK_TOKEN_PREFIX)


def test_tavily_search_hotels_returns_a_url():
    _need("TAVILY_API_KEY")
    found = tavily.search_hotels("Torstraße 1, 10119 Berlin")
    assert not found.mocked and found.error is None
    assert found.results and found.results[0].url.startswith("http")


def test_vonage_client_builds_an_application_jwt():
    _need("VONAGE_APPLICATION_ID", "VONAGE_PRIVATE_KEY_PATH")
    token = vonage.client().http_client.auth.generate_application_jwt()
    claims = jwt.decode(token, options={"verify_signature": False})
    assert claims["application_id"] == os.environ["VONAGE_APPLICATION_ID"]
