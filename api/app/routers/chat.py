"""Guest chat: the Auto-mode guest agent over HTTP, one agent per reservation."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Query, Request, status

from app.agent.context import ContextProvider, get_context_provider
from app.agent.guest import GuestAgent, TurnResult
from app.auth import guest_link
from app.auth import session as staff_session
from app.auth.ratelimit import RateLimit
from app.contracts import ChatRequest, ChatResponse, Message
from app.contracts.common import BERLIN

router = APIRouter(prefix="/chat", tags=["agent"])

# One agent per reservation keeps chat history across requests (in-memory, demo scale).
_agents: dict[str, GuestAgent] = {}

token_limit = RateLimit(max_calls=20, per_seconds=60)
ip_limit = RateLimit(max_calls=60, per_seconds=60)


def guest_or_staff(
    reservation_id: str,
    request: Request,
    x_guest_token: Annotated[str | None, Header()] = None,
    token: Annotated[str | None, Query()] = None,
    ticketanic_session: Annotated[str | None, Cookie()] = None,
) -> None:
    """Signed guest link for this reservation, or a staff session; rate-limited per token and IP."""
    if ticketanic_session and staff_session.decode(ticketanic_session):
        return
    if not guest_link.grants(x_guest_token or token, reservation_id):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "guest link required")
    ip_limit(request)
    token_limit.hit(f"chat:{reservation_id}")


@router.post(
    "/{reservation_id}", response_model=ChatResponse, dependencies=[Depends(guest_or_staff)]
)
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
