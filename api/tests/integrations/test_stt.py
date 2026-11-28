import asyncio

from app.integrations import stt


def test_mock_transcript_by_default():
    assert asyncio.run(stt.transcribe(b"", "de")) == stt.MOCK_TRANSCRIPT


def test_backend_can_be_replaced():
    async def echo(audio: bytes, language: str) -> str:
        return f"{language}:{len(audio)}"

    stt.set_backend(echo)
    try:
        assert asyncio.run(stt.transcribe(b"abc", "en")) == "en:3"
    finally:
        stt.set_backend(stt.mock_transcribe)
