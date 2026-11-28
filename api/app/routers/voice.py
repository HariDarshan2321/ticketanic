from datetime import timedelta

from fastapi import APIRouter

from app.contracts import VoiceToken
from app.routers._stub import require_fixtures
from app.settings import SNAPSHOT_AT

router = APIRouter(prefix="/voice", tags=["agent"])

GRADIUM_STT_URL = "wss://api.gradium.ai/api/speech/asr"
GRADIUM_TTS_URL = "wss://api.gradium.ai/api/speech/tts"


@router.get("/token", response_model=VoiceToken)
def voice_token():
    # TODO(A2): mint a short-lived Gradium token server-side; never ship the API key.
    require_fixtures("A2")
    return VoiceToken(
        token="fixture-token",  # noqa: S106 - fixture placeholder, not a credential
        expires_at=SNAPSHOT_AT + timedelta(minutes=5),
        stt_url=GRADIUM_STT_URL,
        tts_url=GRADIUM_TTS_URL,
    )
