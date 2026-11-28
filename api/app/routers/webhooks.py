from typing import Annotated, Any

from fastapi import APIRouter, Body

from app.contracts import WebhookAck
from app.routers._stub import require_fixtures

router = APIRouter(prefix="/webhooks/vonage", tags=["agent"])


@router.post("/inbound", response_model=WebhookAck)
def vonage_inbound(body: Annotated[dict[str, Any], Body()]):
    # TODO(A4): verify the Vonage signed JWT, parse "1"/"2" replies and voice notes.
    require_fixtures("A4")
    return WebhookAck(ok=True)


@router.post("/status", response_model=WebhookAck)
def vonage_status(body: Annotated[dict[str, Any], Body()]):
    # TODO(A4): verify the signature, record delivery status on the case.
    require_fixtures("A4")
    return WebhookAck(ok=True)
