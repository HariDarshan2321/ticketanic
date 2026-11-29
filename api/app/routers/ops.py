"""Ops assistant: text turns over REST, voice turns over WebSocket (same audio framing as /live)."""

import asyncio
import contextlib
import logging
import re
import time
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.agent.ops import STOP, OpsAssistant, conversation, get_ops_assistant
from app.agent.ops_memory import get_memory_store
from app.auth import session as staff_session
from app.auth.session import Staff
from app.contracts import (
    MemoryItem,
    MemoryList,
    OpsEndRequest,
    OpsLiveClientMessage,
    OpsLiveServerMessage,
    OpsTurnRequest,
    OpsTurnResponse,
    SessionUser,
)
from app.integrations import gradium
from app.routers.live import POLICY_VIOLATION, AudioBridge

router = APIRouter(prefix="/ops", tags=["agent"])
log = logging.getLogger("ticketanic.ops")

Assistant = Annotated[OpsAssistant, Depends(get_ops_assistant)]


@router.post("/assistant", response_model=OpsTurnResponse)
async def assistant_turn(body: OpsTurnRequest, user: Staff, assistant: Assistant):
    convo = conversation(user, body.conversation_id)
    return await assistant.turn(convo, body.text, body.confirm, body.case_id)


@router.post("/assistant/end", response_model=MemoryItem | None)
async def assistant_end(body: OpsEndRequest, user: Staff, assistant: Assistant):
    return assistant.end(conversation(user, body.conversation_id))


@router.get("/memory", response_model=MemoryList)
async def memory_list(user: Staff):
    return MemoryList(items=get_memory_store().list(user.name))


@router.post("/memory/{item_id}/forget", response_model=MemoryList)
async def memory_forget(item_id: int, user: Staff):
    store = get_memory_store()
    store.forget(user.name, item_id)
    return MemoryList(items=store.list(user.name))


class OpsLiveSession:
    """Duck-typed for `AudioBridge`: language, send, on_partial, on_final."""

    def __init__(
        self,
        ws: WebSocket,
        user: SessionUser,
        assistant: OpsAssistant,
        tts: bool,
        conversation_id: str | None = None,
    ):
        self.ws = ws
        self.language: str | None = "en"
        self.assistant = assistant
        self.convo = conversation(user, conversation_id)
        self.tts = tts
        self.case_id: str | None = None
        self._lock = asyncio.Lock()
        self._turn: asyncio.Task[None] | None = None
        self.turn_id = 0
        self._reply_ready = False
        self._muted = False

    async def send(self, **fields: object) -> None:
        message = OpsLiveServerMessage.model_validate(fields).model_dump(
            mode="json", exclude_none=True
        )
        async with self._lock:
            await self.ws.send_json(message)

    async def send_turn(self, turn_id: int, **fields: object) -> None:
        """Late messages from a cancelled turn are dropped here."""
        if turn_id == self.turn_id:
            await self.send(turn_id=turn_id, **fields)

    async def on_partial(self, text: str) -> None:
        await self.send(type="transcript_partial", text=text)

    async def on_final(self, text: str) -> None:
        await self.send(type="transcript", text=text)

    @property
    def busy(self) -> bool:
        return bool(self._turn and not self._turn.done())

    def start(self, text: str, confirm: bool | None) -> None:
        self.turn_id += 1
        if self.busy and self._turn:
            self._turn.cancel()
        self._reply_ready = False
        self._muted = False
        self._turn = asyncio.create_task(
            self._run(self.turn_id, text, confirm, time.perf_counter())
        )

    async def interrupt(self, heard: str | None = None) -> bool:
        """Stop the current turn and its TTS; returns False when nothing was running."""
        if self.convo.writing:
            self._muted = True
            return True
        was_busy = self.busy
        self.turn_id += 1
        if self._turn and was_busy:
            self._turn.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._turn
        if self._reply_ready and heard is not None:
            self.assistant.trim_heard(self.convo, heard)
            self._reply_ready = False
        elif not was_busy:
            return False
        await self.send(type="cancelled", turn_id=self.turn_id)
        return True

    async def _run(self, turn_id: int, text: str, confirm: bool | None, started: float) -> None:
        async def emit(kind: str, payload: object) -> None:
            field = "ui_action" if kind == "ui_action" else "tool"
            await self.send_turn(turn_id, type=kind, **{field: payload})

        turn = await self.assistant.turn(self.convo, text, confirm, self.case_id, emit)
        self._reply_ready = True
        await self.send_turn(turn_id, type="turn", turn=turn, latency_ms=turn.latency_ms)
        if self.tts and not self._muted and turn.reply != "Okay.":
            await self._speak(turn_id, turn.reply, started)

    async def _speak(self, turn_id: int, text: str, started: float) -> None:
        async def sentences() -> AsyncIterator[str]:
            for s in re.split(r"(?<=[.!?])\s+", text):
                if s.strip():
                    yield s

        first = True
        try:
            async for chunk in gradium.synthesize(sentences(), "en"):
                if self._muted or turn_id != self.turn_id:
                    return
                latency = round((time.perf_counter() - started) * 1000) if first else None
                first = False
                await self.send_turn(
                    turn_id,
                    type="audio",
                    audio=chunk.audio_b64,
                    sample_rate=chunk.sample_rate,
                    latency_ms=latency,
                )
        except Exception as exc:  # voice fails soft; the client shows the text turn
            log.warning("ops TTS failed: %s", exc)
            await self.send_turn(
                turn_id, type="error", text="Voice output is unavailable; read the reply."
            )

    async def close(self) -> None:
        if self._turn:
            self._turn.cancel()
        self.assistant.end(self.convo)


@router.websocket("/assistant/live")
async def assistant_live(
    websocket: WebSocket,
    ticket: str | None = None,
    audio: str = "pcm_16000",
    tts: bool = True,
    conversation_id: str | None = None,
    assistant: OpsAssistant = Depends(get_ops_assistant),  # noqa: B008
) -> None:
    user = staff_session.decode(ticket, aud="live") if ticket else None
    if user is None:
        await websocket.close(code=POLICY_VIOLATION, reason="staff ticket required")
        return
    await websocket.accept()
    session = OpsLiveSession(websocket, user, assistant, tts and gradium.is_live(), conversation_id)
    bridge = AudioBridge(session, audio)  # type: ignore[arg-type]
    await session.send(type="ready", text=session.convo.id)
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
        with contextlib.suppress(Exception):
            await bridge.close()


async def _on_text(session: OpsLiveSession, raw: str) -> None:
    try:
        msg = OpsLiveClientMessage.model_validate_json(raw)
    except ValidationError:
        await session.send(type="error", text="invalid message")
        return
    if msg.case_id:
        session.case_id = msg.case_id
    if msg.type == "cancel":
        stopped = await session.interrupt(msg.heard)
        if not stopped and session.convo.pending:
            session.start("", False)
    elif msg.type == "confirm":
        session.start("", True)
    elif msg.text and STOP.match(msg.text) and not (session.convo.pending and not session.busy):
        await session.interrupt(msg.heard)
    elif msg.text:
        session.start(msg.text, None)
