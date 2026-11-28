from fastapi import APIRouter

from app import fixtures
from app.contracts import ChatRequest, ChatResponse
from app.routers._stub import require_fixtures

router = APIRouter(prefix="/chat", tags=["agent"])


@router.post("/{reservation_id}", response_model=ChatResponse)
def chat(reservation_id: str, body: ChatRequest):
    # TODO(A7): guest agent turn with case/KB tools and code guardrails.
    require_fixtures("A7")
    return fixtures.chat()
