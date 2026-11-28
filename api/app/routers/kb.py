"""Knowledge-base fixes: list them and approve, edit or reject by name."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.agent import learn
from app.agent.kb_store import KBStore
from app.auth.session import STAFF_ONLY, Staff, signed_by_session
from app.contracts import ApprovalRequest, KBFix, KBRevision
from app.routers._stub import not_found

router = APIRouter(prefix="/kb", tags=["agent"], dependencies=STAFF_ONLY)

Store = Annotated[KBStore, Depends(learn.get_kb_store)]


@router.get("", response_model=list[KBFix])
def list_kb(
    store: Store,
    status: Annotated[Literal["pending", "approved", "rejected"], Query()] = "pending",
):
    return learn.list_kb_fixes(store, status)


@router.post("/{entry_id}/approve", response_model=KBRevision)
def approve_kb(entry_id: str, body: ApprovalRequest, store: Store, user: Staff):
    try:
        return learn.review_kb_fix(store, entry_id, signed_by_session(body, user))
    except LookupError as exc:
        raise not_found(f"pending kb fix {entry_id}") from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
