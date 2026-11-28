from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app import fixtures
from app.contracts import ApprovalRequest, KBFix, KBRevision
from app.routers._stub import not_found, require_fixtures
from app.settings import SNAPSHOT_AT

router = APIRouter(prefix="/kb", tags=["agent"])


@router.get("", response_model=list[KBFix])
def list_kb(status: Annotated[Literal["pending", "approved", "rejected"], Query()] = "pending"):
    # TODO(A10): pending fixes drafted by the learning loop, from kb_revisions.
    require_fixtures("A10")
    return [f for f in fixtures.kb_fixes() if f.proposed.status == status]


@router.post("/{entry_id}/approve", response_model=KBRevision)
def approve_kb(entry_id: str, body: ApprovalRequest):
    # TODO(A10): write the approved revision; the guest agent reads it on the next turn.
    require_fixtures("A10")
    fix = next((f for f in fixtures.kb_fixes() if f.entry_id == entry_id), None)
    if fix is None:
        raise not_found(f"kb fix {entry_id}")
    revision = fix.proposed.model_copy(deep=True)
    revision.status = "rejected" if body.action == "reject" else "approved"
    revision.approved_by = body.approver
    revision.ts = SNAPSHOT_AT
    if body.action == "edit" and body.edited_text:
        revision.body = body.edited_text
    return revision
