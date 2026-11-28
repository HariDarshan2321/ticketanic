import httpx
from fastapi import APIRouter, HTTPException, status

from app.contracts import VoiceToken
from app.integrations import gradium

router = APIRouter(prefix="/voice", tags=["agent"])


@router.get("/token", response_model=VoiceToken)
async def voice_token():
    """Single-use Gradium token for one browser WebSocket; `mock-` token when no key is set."""
    try:
        return await gradium.mint_browser_token()
    except httpx.HTTPError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Could not create Gradium token") from exc
