from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app import fixtures
from app.contracts import LiveClientMessage, LiveServerMessage
from app.settings import get_settings

router = APIRouter(tags=["agent"])


@router.websocket("/live/{reservation_id}")
async def live(websocket: WebSocket, reservation_id: str) -> None:
    # TODO(A7/A8): stream transcript -> Auto replies (Gemini + Gradium TTS) or Assist tips.
    await websocket.accept()
    if not get_settings().use_fixtures:
        await websocket.close(code=1011, reason="Not implemented yet (A7/A8)")
        return
    await websocket.send_json(LiveServerMessage(type="mode", mode="assist").model_dump(mode="json"))
    try:
        while True:
            try:
                incoming = LiveClientMessage.model_validate_json(await websocket.receive_text())
            except ValidationError:
                continue
            if incoming.text:
                echo = LiveServerMessage(type="transcript", text=incoming.text)
                await websocket.send_json(echo.model_dump(mode="json"))
            if incoming.type == "transcript_final":
                for tip in fixtures.live_tips():
                    message = LiveServerMessage(type="tip", tip=tip)
                    await websocket.send_json(message.model_dump(mode="json"))
    except WebSocketDisconnect:
        return
