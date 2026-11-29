"""Speech-to-text for field voice notes: Gradium with a key, a fixed mock transcript without."""

import logging
from collections.abc import Awaitable, Callable

from app.integrations import gradium

log = logging.getLogger(__name__)

Transcriber = Callable[[bytes, str | None], Awaitable[str]]

MOCK_TRANSCRIPT = "Batteries done, keypad green, backup checked."


async def mock_transcribe(audio: bytes, language: str | None) -> str:
    return MOCK_TRANSCRIPT


async def gradium_transcribe(audio: bytes, language: str | None) -> str:
    if not audio or not gradium.is_live():
        return await mock_transcribe(audio, language)
    try:
        return await gradium.transcribe_file(audio, language)
    except Exception as exc:
        # Never fall back to the mock text live: it would read as a real "done" from the field.
        log.warning("gradium voice-note STT failed: %s", type(exc).__name__)
        return ""


_backend: Transcriber = gradium_transcribe


def set_backend(backend: Transcriber) -> None:
    global _backend
    _backend = backend


async def transcribe(audio: bytes, language: str | None) -> str:
    """Return the transcript of `audio` (Ogg/Opus) in `language`; None auto-detects."""
    return await _backend(audio, language)
