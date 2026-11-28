from typing import Annotated

from fastapi import APIRouter, Query

from app import fixtures
from app.contracts import ApprovalRequest, ApprovalStatus, CardRecord
from app.routers._stub import not_found, require_fixtures
from app.settings import SNAPSHOT_AT

router = APIRouter(prefix="/cards", tags=["agent"])


@router.get("", response_model=list[CardRecord])
def list_cards(status: Annotated[ApprovalStatus | None, Query()] = None):
    # TODO(A11): cards table (approved + drafts from card learning).
    require_fixtures("A11")
    return [c for c in fixtures.cards() if status is None or c.status == status]


@router.post("/{card_id}/approve", response_model=CardRecord)
def approve_card(card_id: str, body: ApprovalRequest):
    # TODO(A11): validate edited YAML against Card, write a new version.
    require_fixtures("A11")
    record = next((c for c in fixtures.cards() if c.card_id == card_id), None)
    if record is None:
        raise not_found(f"card {card_id}")
    updated = record.model_copy(deep=True)
    updated.status = "rejected" if body.action == "reject" else "approved"
    updated.approved_by = body.approver
    updated.ts = SNAPSHOT_AT
    return updated
