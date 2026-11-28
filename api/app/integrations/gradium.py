"""Gradium streaming STT/TTS over WebSocket, and short-lived browser tokens.

Wire protocol: https://docs.gradium.ai/api-reference/endpoint/stt-websocket and
https://docs.gradium.ai/api-reference/endpoint/tts-websocket.
"""

import asyncio
import base64
import contextlib
import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Self

import httpx
from pydantic_settings import BaseSettings, SettingsConfigDict
from websockets.asyncio.client import ClientConnection, connect

from app.contracts import VoiceToken
from app.settings import API_DIR, REPO_DIR, get_settings

log = logging.getLogger(__name__)

API_URL = "https://api.gradium.ai/api"
TOKEN_URL = f"{API_URL}/api-keys/token"
STT_URL = "wss://api.gradium.ai/api/speech/asr"
TTS_URL = "wss://api.gradium.ai/api/speech/tts"
LANGUAGES = ("en", "de", "fr", "es", "pt")
MOCK_TOKEN_PREFIX = "mock-"  # noqa: S105 - marker, not a credential
TIMEOUT_S = 5.0
FILE_TIMEOUT_S = 30.0
FILE_CHUNK_BYTES = 32_000
DEFAULT_VOICE_ID = "Bla6SbVMczYnOhfK"


class GradiumConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="GRADIUM_", env_file=(REPO_DIR / ".env", API_DIR / ".env"), extra="ignore"
    )

    # Doc example voice; set GRADIUM_VOICE_IDS='{"de": "..."}' for a voice per language.
    voice_id: str = DEFAULT_VOICE_ID
    voice_ids: dict[str, str] = {}
    stt_delay_in_frames: int = 10
    tts_output_format: str = "pcm"

    def voice_for(self, language: str) -> str:
        return self.voice_ids.get(language) or self.voice_id or DEFAULT_VOICE_ID


def api_key() -> str:
    return get_settings().gradium_api_key.get_secret_value()


def is_live() -> bool:
    return bool(api_key()) and not get_settings().fallback


def stt_language(language: str | None) -> str:
    return language if language in LANGUAGES else "any"


async def mint_browser_token() -> VoiceToken:
    """Single-use token for one browser WebSocket; the API key stays on the server."""
    if not is_live():
        return VoiceToken(
            token=f"{MOCK_TOKEN_PREFIX}token",
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
            stt_url=STT_URL,
            tts_url=TTS_URL,
            mocked=True,
        )
    async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
        response = await client.get(TOKEN_URL, headers={"x-api-key": api_key()})
        response.raise_for_status()
        body = response.json()
    return VoiceToken(
        token=body["token"], expires_at=body["expires_at"], stt_url=STT_URL, tts_url=TTS_URL
    )


# --- STT -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Partial:
    text: str


@dataclass(frozen=True)
class Flush:
    flush_id: int


@dataclass(frozen=True)
class TurnEnd:
    text: str


SttAction = Partial | Flush | TurnEnd


@dataclass
class TurnDetector:
    """Semantic-VAD turn taking: flush after N quiet steps, the turn ends on `flushed`."""

    threshold: float = 0.5
    quiet_steps: int = 3
    _segments: list[str] = field(default_factory=list)
    _quiet: int = 0
    _flush_id: int = 0
    _pending_flush: int | None = None

    @property
    def transcript(self) -> str:
        return " ".join(s.strip() for s in self._segments if s.strip())

    def feed(self, msg: dict[str, Any]) -> list[SttAction]:
        kind = msg.get("type")
        if kind == "text" and msg.get("text"):
            self._segments.append(msg["text"])
            self._quiet = 0
            return [Partial(self.transcript)]
        if kind in ("step", "vad"):
            return self._on_step(msg)
        if kind == "flushed" and msg.get("flush_id") == self._pending_flush:
            return self._end_turn()
        return []

    def force_end(self) -> list[SttAction]:
        return self._end_turn() if self.transcript else []

    def _on_step(self, msg: dict[str, Any]) -> list[SttAction]:
        horizons = msg.get("vad") or []
        if not horizons:
            return []
        quiet = horizons[-1].get("inactivity_prob", 0.0) > self.threshold
        self._quiet = self._quiet + 1 if quiet else 0
        if self._quiet >= self.quiet_steps and self.transcript and self._pending_flush is None:
            self._flush_id += 1
            self._pending_flush = self._flush_id
            return [Flush(self._flush_id)]
        return []

    def _end_turn(self) -> list[SttAction]:
        text = self.transcript
        self._segments.clear()
        self._quiet = 0
        self._pending_flush = None
        return [TurnEnd(text)] if text else []


class SttSession:
    """One server-side STT stream (API key auth), fed with raw PCM from the browser."""

    def __init__(self, language: str | None, input_format: str = "pcm_16000") -> None:
        self.language = stt_language(language)
        self.input_format = input_format
        self._ws: ClientConnection | None = None
        self._ended = False

    async def __aenter__(self) -> Self:
        self._ws = await connect(
            STT_URL, additional_headers={"x-api-key": api_key()}, open_timeout=TIMEOUT_S
        )
        config = GradiumConfig()
        await self._send(
            {
                "type": "setup",
                "model_name": "default",
                "input_format": self.input_format,
                "json_config": {
                    "language": self.language,
                    "delay_in_frames": config.stt_delay_in_frames,
                },
            }
        )
        ready = json.loads(await asyncio.wait_for(self._ws.recv(), TIMEOUT_S))
        if ready.get("type") != "ready":
            raise RuntimeError(f"Gradium STT setup failed: {ready.get('message', ready)}")
        return self

    async def __aexit__(self, *exc: object) -> None:
        if self._ws is not None:
            if not self._ended:
                with contextlib.suppress(Exception):
                    await self._send({"type": "end_of_stream"})
            await self._ws.close()

    async def send_audio(self, pcm: bytes) -> None:
        await self._send({"type": "audio", "audio": base64.b64encode(pcm).decode()})

    async def end_of_stream(self) -> None:
        self._ended = True
        await self._send({"type": "end_of_stream"})

    async def flush(self, flush_id: int) -> None:
        await self._send({"type": "flush", "flush_id": flush_id})

    async def messages(self) -> AsyncIterator[dict[str, Any]]:
        async for raw in self._connection():
            msg = json.loads(raw)
            if msg.get("type") == "error":
                raise RuntimeError(f"Gradium STT error: {msg.get('message')}")
            if msg.get("type") == "end_of_stream":
                return
            yield msg

    async def _send(self, msg: dict[str, Any]) -> None:
        await self._connection().send(json.dumps(msg))

    def _connection(self) -> ClientConnection:
        if self._ws is None:
            raise RuntimeError("Gradium STT session is not open")
        return self._ws


async def transcribe_file(audio: bytes, language: str | None, input_format: str = "opus") -> str:
    """Whole-file STT (WhatsApp voice notes are Ogg/Opus): stream it, end the stream, join text."""
    segments: list[str] = []
    async with asyncio.timeout(FILE_TIMEOUT_S), SttSession(language, input_format) as session:
        for start in range(0, len(audio), FILE_CHUNK_BYTES):
            await session.send_audio(audio[start : start + FILE_CHUNK_BYTES])
        await session.end_of_stream()
        async for msg in session.messages():
            if msg.get("type") == "text" and msg.get("text"):
                segments.append(msg["text"].strip())
    return " ".join(s for s in segments if s)


# --- TTS -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class AudioChunk:
    audio_b64: str
    sample_rate: int


async def synthesize(sentences: AsyncIterator[str], language: str) -> AsyncIterator[AudioChunk]:
    """Stream sentences into one TTS socket and yield audio as it arrives.

    Mock mode yields nothing; the client then speaks `agent_text` itself.
    """
    if not is_live():
        async for _ in sentences:
            pass
        return
    config = GradiumConfig()
    async with connect(
        TTS_URL, additional_headers={"x-api-key": api_key()}, open_timeout=TIMEOUT_S
    ) as ws:
        setup = {
            "type": "setup",
            "model_name": "default",
            "voice_id": config.voice_for(language),
            "output_format": config.tts_output_format,
        }
        await ws.send(json.dumps(setup))
        ready = json.loads(await asyncio.wait_for(ws.recv(), TIMEOUT_S))
        if ready.get("type") != "ready":
            raise RuntimeError(f"Gradium TTS setup failed: {ready.get('message', ready)}")
        sample_rate = int(ready.get("sample_rate", 48000))
        sender = asyncio.create_task(_send_sentences(ws, sentences))
        try:
            async for raw in ws:
                msg = json.loads(raw)
                if msg.get("type") == "audio":
                    yield AudioChunk(msg["audio"], sample_rate)
                elif msg.get("type") == "error":
                    raise RuntimeError(f"Gradium TTS error: {msg.get('message')}")
                elif msg.get("type") == "end_of_stream":
                    break
        finally:
            sender.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await sender


async def _send_sentences(ws: ClientConnection, sentences: AsyncIterator[str]) -> None:
    first = True
    async for sentence in sentences:
        # <flush> after the first sentence gets audio out fast; more flushes hurt prosody.
        suffix = " <flush>" if first else " "
        await ws.send(json.dumps({"type": "text", "text": sentence + suffix}))
        first = False
    await ws.send(json.dumps({"type": "text", "text": " <flush>"}))
    await ws.send(json.dumps({"type": "end_of_stream"}))
