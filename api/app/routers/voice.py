"""Gradium browser token and the dev-only live call test page."""

from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import HTMLResponse

from app.auth.session import STAFF_ONLY
from app.contracts import VoiceToken
from app.integrations import gradium

router = APIRouter(prefix="/voice", tags=["agent"])

TEST_PAGE = Path(__file__).resolve().parent.parent / "static" / "live_test.html"


@router.get("/token", response_model=VoiceToken, dependencies=STAFF_ONLY)
async def voice_token():
    """Single-use Gradium token for one browser WebSocket; `mock-` token when no key is set."""
    try:
        return await gradium.mint_browser_token()
    except httpx.HTTPError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Could not create Gradium token") from exc


async def voice_test_page(_: Request) -> HTMLResponse:
    """Dev-only page for the token, mic and /live flow, on the API origin (not in OpenAPI)."""
    return HTMLResponse(TEST_PAGE.read_text())


router.add_route("/voice/test", voice_test_page, methods=["GET"], include_in_schema=False)
