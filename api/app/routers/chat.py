"""Guest chat: the Auto-mode guest agent over HTTP, one agent per reservation."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends

from app.agent.context import ContextProvider, get_context_provider
from app.agent.guest import GuestAgent, TurnResult
from app.contracts import ChatRequest, ChatResponse, Message
from app.contracts.common import BERLIN

router = APIRouter(prefix="/chat", tags=["agent"])

# One agent per reservation keeps chat history across requests (in-memory, demo scale).
_agents: dict[str, GuestAgent] = {}


@router.post("/{reservation_id}", response_model=ChatResponse)
async def chat(
    reservation_id: str,
    body: ChatRequest,
    provider: ContextProvider = Depends(get_context_provider),  # noqa: B008
):
    agent = _agents.get(reservation_id)
    if agent is None or agent.provider is not provider:
        agent = _agents[reservation_id] = GuestAgent(reservation_id, provider, channel="chat")
    asked_at = datetime.now(BERLIN)
    [result] = [out async for out in agent.turn(body.text) if isinstance(out, TurnResult)]
    return ChatResponse(
        reply=result.reply,
        handover=result.handover,
        case_id=result.case_id,
        guardrail_flags=result.flags,
        messages=[
            _message(agent, provider, "guest", body.text, asked_at),
            _message(agent, provider, "agent", result.reply, datetime.now(BERLIN)),
        ],
    )


def _message(
    agent: GuestAgent,
    provider: ContextProvider,
    sender: Literal["guest", "agent"],
    text: str,
    ts: datetime,
) -> Message:
    return Message(
        conversation_id=agent.conversation_id,
        reservation_id=agent.reservation_id,
        ts=ts,
        seq=provider.next_seq(),
        sender=sender,
        channel="chat",
        text=text,
    )
