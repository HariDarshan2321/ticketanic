"""Speech-to-text interface for field voice notes; the Gradium backend (A2) plugs in here."""

from collections.abc import Awaitable, Callable

Transcriber = Callable[[bytes, str], Awaitable[str]]

MOCK_TRANSCRIPT = "Batteries done, keypad green, backup checked."


async def mock_transcribe(audio: bytes, language: str) -> str:
    return MOCK_TRANSCRIPT


_backend: Transcriber = mock_transcribe


def set_backend(backend: Transcriber) -> None:
    global _backend
    _backend = backend


async def transcribe(audio: bytes, language: str) -> str:
    """Return the transcript of `audio` (any container Gradium accepts) in `language`."""
    return await _backend(audio, language)
