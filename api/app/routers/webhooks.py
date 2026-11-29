"""Vonage inbound and status webhooks; the signature is checked first."""

import logging
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Request, status

from app.agent import guest_channels
from app.agent.context import ContextProvider, get_context_provider
from app.contracts import WebhookAck
from app.integrations import vonage

router = APIRouter(prefix="/webhooks/vonage", tags=["agent"])
log = logging.getLogger(__name__)


async def _verified(request: Request) -> None:
    try:
        vonage.check_webhook(
            request.headers.get("authorization"),
            await request.body(),
            request.query_params.get("t"),
        )
    except vonage.SignatureError as err:
        log.warning("vonage webhook rejected: %s", err)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid signature") from err


async def _voice_note(msg: vonage.InboundMessage) -> None:
    try:
        await vonage.voice_note_event(msg)
    except Exception:
        log.exception("voice note failed uuid=%s", msg.message_uuid)


async def _unknown_sender(provider: ContextProvider, msg: vonage.InboundMessage) -> None:
    """No guest replies over WhatsApp: a human gets a case with the text (never echoed back)."""
    number = vonage.normalise_number(msg.from_)
    text = msg.text if msg.message_type == "text" and msg.text else f"({msg.message_type} message)"
    try:
        await guest_channels.open_unknown_case(provider, "whatsapp", number, text)
    except Exception:
        log.exception("unknown sender case failed uuid=%s", msg.message_uuid)


@router.post("/inbound", response_model=WebhookAck)
async def vonage_inbound(
    body: Annotated[dict[str, Any], Body()],
    request: Request,
    background: BackgroundTasks,
    provider: Annotated[ContextProvider, Depends(get_context_provider)],
):
    await _verified(request)
    msg = vonage.InboundMessage.parse(body)
    # A pending field task wins: a staff reply is never read as a guest message.
    if vonage.normalise_number(msg.from_) not in vonage.LAST_TASK:
        await _unknown_sender(provider, msg)
    elif msg.message_type == "text":
        vonage.text_reply_event(msg)
    elif msg.message_type == "audio":
        # Download + STT is slow; Vonage retries if we do not answer quickly.
        background.add_task(_voice_note, msg)
    else:
        log.info("vonage inbound ignored type=%s", msg.message_type)
    return WebhookAck(ok=True)


@router.post("/status", response_model=WebhookAck)
async def vonage_status(body: Annotated[dict[str, Any], Body()], request: Request):
    await _verified(request)
    vonage.record_status(body)
    return WebhookAck(ok=True)
