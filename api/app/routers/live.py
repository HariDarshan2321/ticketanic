"""Live call: one stream, two modes. Protocol in docs/api.md ("Live call WebSocket")."""

import asyncio
import contextlib
import logging
import time
from collections.abc import AsyncIterator
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.agent.context import ContextProvider, get_context_provider
from app.agent.copilot import Copilot
from app.agent.guest import AgentSentence, GuestAgent, TurnResult
from app.agent.llm import default_llm
from app.auth import guest_link
from app.auth import session as staff_session
from app.auth.ratelimit import RateLimit
from app.contracts import LiveClientMessage, LiveMode, LiveServerMessage
from app.integrations import gradium

router = APIRouter(tags=["agent"])
log = logging.getLogger("ticketanic.live")

TIP_DEBOUNCE_S = 1.0
BARGE_IN_WORDS = 3
DUPLICATE_FINAL_S = 3.0
POLICY_VIOLATION = 1008
TRY_AGAIN_LATER = 1013
STT_RETRY_S = 2.0

guest_call_limit = RateLimit(max_calls=10, per_seconds=600)
ip_call_limit = RateLimit(max_calls=30, per_seconds=600)


class LiveSession:
    def __init__(
        self,
        ws: WebSocket,
        reservation_id: str,
        provider: ContextProvider,
        mode: LiveMode,
        language: str | None,
        agent_language: str,
        server_tts: bool,
        staff: bool = False,
    ) -> None:
        self.ws = ws
        self.staff = staff
        self.mode: LiveMode = mode
        self.language = language
        self.server_tts = server_tts
        self.agent = GuestAgent(reservation_id, provider, channel="voice", language=language)
        self.copilot = Copilot(
            reservation_id, provider, agent_language=agent_language, llm=default_llm()
        )
        self.transcript: list[str] = []
        self.partial = ""
        self.last_word_at: float | None = None
        self._lock = asyncio.Lock()
        self._reply: asyncio.Task[None] | None = None
        self._tips: asyncio.Task[None] | None = None
        self._sent_tips: set[tuple[str, str]] = set()
        self._last_final: tuple[str, float] | None = None
        self._ending: TurnResult | None = None

    async def send(self, **fields: object) -> None:
        message = LiveServerMessage.model_validate(fields).model_dump(
            mode="json", exclude_none=True
        )
        async with self._lock:
            await self.ws.send_json(message)

    async def on_partial(self, text: str) -> None:
        self.agent.prefetch()
        self.copilot.prefetch()
        self.partial = text
        self.last_word_at = time.perf_counter()
        await self.send(type="transcript_partial", text=text)
        if self._reply and not self._reply.done() and len(text.split()) >= BARGE_IN_WORDS:
            self._reply.cancel()
        if self.mode == "assist":
            self._schedule_tips(TIP_DEBOUNCE_S)

    async def on_final(self, text: str) -> None:
        stopped = self.last_word_at or time.perf_counter()
        self.partial = ""
        self.last_word_at = None
        text = text.strip()
        if not text or self._is_duplicate(text):
            return
        self.transcript.append(text)
        await self.send(type="transcript", text=text)
        if self.mode == "auto":
            if self._reply:
                self._reply.cancel()
            self._reply = asyncio.create_task(self._answer(text, stopped))
        else:
            self._schedule_tips(0)

    def _is_duplicate(self, text: str) -> bool:
        # STT can end one utterance twice (VAD flush + late segment); answer it once.
        key, now = text.casefold(), time.perf_counter()
        last = self._last_final
        self._last_final = (key, now)
        return last is not None and last[0] == key and now - last[1] < DUPLICATE_FINAL_S

    async def set_mode(self, mode: LiveMode) -> None:
        self.mode = mode
        await self.send(type="mode", mode=mode)
        if mode == "assist":
            if self._reply and self._reply is not asyncio.current_task():
                self._reply.cancel()
            self._schedule_tips(0)

    async def close(self) -> None:
        for task in (self._reply, self._tips):
            if task:
                task.cancel()

    async def _answer(self, text: str, stopped: float) -> None:
        audio_queue: asyncio.Queue[str | None] = asyncio.Queue()
        tts = asyncio.create_task(self._speak(audio_queue, stopped)) if self.server_tts else None
        first = True
        try:
            async for out in self.agent.turn(text):
                if isinstance(out, AgentSentence):
                    latency = _ms_since(stopped) if first else None
                    if first:
                        log.info("latency guest_stopped->first_agent_text_ms=%d", latency)
                        first = False
                    await self.send(type="agent_text", text=out.text, latency_ms=latency)
                    await audio_queue.put(out.text)
                elif isinstance(out, TurnResult):
                    await self._after_turn(out)
        except asyncio.CancelledError:
            if tts:
                tts.cancel()  # barge-in: stop speaking at once
            raise
        await audio_queue.put(None)
        if tts:
            with contextlib.suppress(Exception):
                await tts
        await self._end_call()

    async def _end_call(self) -> None:
        ending, self._ending = self._ending, None
        if ending is not None and not self.staff:
            await self.send(type="call_end", text=ending.reply, callback_by=ending.callback_by)

    async def _after_turn(self, result: TurnResult) -> None:
        await self.send(type="agent_reply", text=result.reply)
        self._ending = result if result.end_call else None
        if result.handover:
            await self.send(type="handover", text=result.summary or result.reason)
            await self.set_mode("assist")

    async def _speak(self, queue: asyncio.Queue[str | None], stopped: float) -> None:
        async def sentences() -> AsyncIterator[str]:
            while (sentence := await queue.get()) is not None:
                yield sentence

        first = True
        lang = self.agent.lang(await self.agent.context())
        try:
            async for chunk in gradium.synthesize(sentences(), lang):
                latency = _ms_since(stopped) if first else None
                if first:
                    log.info("latency guest_stopped->first_agent_audio_ms=%d", latency)
                    first = False
                await self.send(
                    type="agent_audio",
                    audio=chunk.audio_b64,
                    sample_rate=chunk.sample_rate,
                    latency_ms=latency,
                )
        except Exception as exc:  # voice fails soft: the client still has agent_text to show/speak
            log.warning("TTS failed: %s", type(exc).__name__)
            await self.send(type="error", text="tts unavailable; speak agent_text locally")

    def _schedule_tips(self, delay: float) -> None:
        # Copilot tips carry internal context: staff connections only.
        if not self.staff:
            return
        if self._tips and not self._tips.done():
            self._tips.cancel()
        self._tips = asyncio.create_task(self._push_tips(delay))

    async def _push_tips(self, delay: float) -> None:
        await asyncio.sleep(delay)
        text = " ".join([*self.transcript, self.partial]).strip()
        if not text:
            return
        for tip in await self.copilot.tips(text, self.language):
            key = (tip.kind, tip.text)
            if key not in self._sent_tips:
                self._sent_tips.add(key)
                await self.send(type="tip", tip=tip)


def _ms_since(start: float) -> int:
    return round((time.perf_counter() - start) * 1000)


class AudioBridge:
    """Browser PCM frames -> Gradium STT -> session partial/final callbacks."""

    def __init__(self, session: LiveSession, input_format: str) -> None:
        self.session = session
        self.input_format = input_format
        self._stt: gradium.SttSession | None = None
        self._reader: asyncio.Task[None] | None = None
        self._warned = False
        self._retry_at = 0.0

    async def feed(self, pcm: bytes) -> None:
        if not gradium.is_live():
            if not self._warned:
                self._warned = True
                await self.session.send(
                    type="error", text="server STT needs GRADIUM_API_KEY; send transcript events"
                )
            return
        if self._stt is None and time.monotonic() < self._retry_at:
            return
        try:
            if self._stt is None:
                stt = await gradium.SttSession(
                    self.session.language, self.input_format
                ).__aenter__()
                self._stt = stt
                self._reader = asyncio.create_task(self._read(stt))
            await self._stt.send_audio(pcm)
        except (
            Exception
        ) as exc:  # a dead STT socket must not kill the call; reopen on a later frame
            log.warning("STT unavailable: %s", type(exc).__name__)
            await self._drop(self._stt)
            self._retry_at = time.monotonic() + STT_RETRY_S
            await self.session.send(type="error", text="stt unavailable; reconnecting")

    async def _read(self, stt: gradium.SttSession) -> None:
        detector = gradium.TurnDetector()
        try:
            async for msg in stt.messages():
                for action in detector.feed(msg):
                    if isinstance(action, gradium.Partial):
                        await self.session.on_partial(action.text)
                    elif isinstance(action, gradium.Flush):
                        await stt.flush(action.flush_id)
                    elif isinstance(action, gradium.TurnEnd):
                        await self.session.on_final(action.text)
        except Exception as exc:
            log.warning("STT stream ended: %s", type(exc).__name__)
            await self.session.send(type="error", text="stt stream ended")
        finally:
            await self._drop(stt)

    async def _drop(self, stt: gradium.SttSession | None) -> None:
        if stt is None:
            return
        if self._stt is stt:
            self._stt = None
        with contextlib.suppress(Exception):
            await stt.__aexit__(None, None, None)

    async def close(self) -> None:
        if self._reader:
            self._reader.cancel()
        await self._drop(self._stt)


@router.websocket("/live/{reservation_id}")
async def live(
    websocket: WebSocket,
    reservation_id: str,
    mode: LiveMode = "auto",
    lang: str | None = None,
    agent_lang: str = "de",
    audio: str = "pcm_16000",
    tts: Literal["server", "client"] | None = None,
    ticket: str | None = None,
    token: str | None = None,
    provider: ContextProvider = Depends(get_context_provider),  # noqa: B008
) -> None:
    staff = ticket is not None and staff_session.decode(ticket, aud="live") is not None
    if (ticket is not None and not staff) or (mode == "assist" and not staff):
        await websocket.close(code=POLICY_VIOLATION, reason="staff ticket required")
        return
    if not staff:
        if not guest_link.grants(token, reservation_id):
            await websocket.close(code=POLICY_VIOLATION, reason="guest link required")
            return
        try:
            ip_call_limit.hit(websocket.client.host if websocket.client else "unknown")
            guest_call_limit.hit(f"live:{reservation_id}")
        except HTTPException:
            await websocket.close(code=TRY_AGAIN_LATER, reason="too many calls")
            return
    await websocket.accept()
    server_tts = (tts or ("server" if gradium.is_live() else "client")) == "server"
    session = LiveSession(
        websocket, reservation_id, provider, mode, lang, agent_lang, server_tts, staff
    )
    bridge = AudioBridge(session, audio)
    await session.send(type="mode", mode=mode)
    try:
        while True:
            frame = await websocket.receive()
            if frame["type"] == "websocket.disconnect":
                break
            if frame.get("bytes") is not None:
                await bridge.feed(frame["bytes"])
            elif frame.get("text") is not None:
                await _on_text(session, frame["text"])
    except WebSocketDisconnect:
        pass
    finally:
        await session.close()
        await bridge.close()


async def _on_text(session: LiveSession, raw: str) -> None:
    try:
        msg = LiveClientMessage.model_validate_json(raw)
    except ValidationError:
        await session.send(type="error", text="invalid message")
        return
    if msg.type == "set_mode" and msg.mode == "assist" and not session.staff:
        await session.send(type="error", text="assist mode needs a staff ticket")
    elif msg.type == "set_mode" and msg.mode:
        await session.set_mode(msg.mode)
    elif msg.type == "transcript_partial" and msg.text:
        await session.on_partial(msg.text)
    elif msg.type == "transcript_final" and msg.text:
        await session.on_final(msg.text)
