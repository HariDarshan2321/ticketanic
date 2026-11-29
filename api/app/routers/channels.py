"""Signed relay endpoint for guest messages from Airbnb, Booking and email."""

import hmac
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.agent import guest_channels as gc
from app.agent.context import ContextProvider, get_context_provider
from app.contracts import ChannelInbound, ChannelReply
from app.integrations.notify import SIGNATURE_HEADER, sign

router = APIRouter(prefix="/channels", tags=["agent"])
log = logging.getLogger(__name__)

NOT_FOUND_LINE = gc.ASK_LINE


async def _verified(request: Request) -> bytes:
    secret = gc.channel_settings().channel_webhook_secret.get_secret_value()
    given = request.headers.get(SIGNATURE_HEADER, "")
    raw = await request.body()
    if not secret or not hmac.compare_digest(given.encode(), sign(secret, raw).encode()):
        log.warning("channel webhook rejected")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid signature")
    return raw


@router.post("/inbound", response_model=ChannelReply)
async def channel_inbound(
    request: Request, provider: Annotated[ContextProvider, Depends(get_context_provider)]
) -> ChannelReply:
    raw = await _verified(request)
    try:
        body = ChannelInbound.model_validate_json(raw)
    except ValueError as err:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid body") from err
    thread = (body.channel, body.external_thread_id)
    rsv = gc.find_reservation(body.channel, body.reservation_id) or gc.THREADS.get(thread)
    if rsv is None:
        case_id = await gc.open_unknown_case(
            provider, body.channel, body.external_thread_id, body.text, body.guest_name
        )
        return ChannelReply(reply_text=gc.ASK_LINE, handover=True, case_id=case_id)
    gc.THREADS[thread] = rsv
    answer = await gc.answer_guest(provider, rsv, body.channel, body.external_thread_id, body.text)
    return ChannelReply(reply_text=answer.reply, handover=answer.handover, case_id=answer.case_id)
