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
        stt.set_backend(stt.gradium_transcribe)


def test_live_key_uses_gradium(monkeypatch):
    async def fake_file(audio: bytes, language: str) -> str:
        return f"gradium:{language}"

    monkeypatch.setattr(stt.gradium, "is_live", lambda: True)
    monkeypatch.setattr(stt.gradium, "transcribe_file", fake_file)
    assert asyncio.run(stt.transcribe(b"ogg", "de")) == "gradium:de"


def test_live_failure_returns_empty_not_mock(monkeypatch):
    async def broken(audio: bytes, language: str) -> str:
        raise OSError("down")

    monkeypatch.setattr(stt.gradium, "is_live", lambda: True)
    monkeypatch.setattr(stt.gradium, "transcribe_file", broken)
    assert asyncio.run(stt.transcribe(b"ogg", "de")) == ""
