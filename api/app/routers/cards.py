"""Playbook cards: list them and approve, edit or reject drafts by name."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.agent import learn
from app.agent.kb_store import CardStore
from app.auth.session import STAFF_ONLY, Staff, signed_by_session
from app.contracts import ApprovalRequest, ApprovalStatus, CardRecord
from app.routers._stub import not_found

router = APIRouter(prefix="/cards", tags=["agent"], dependencies=STAFF_ONLY)

Store = Annotated[CardStore, Depends(learn.get_card_store)]


@router.get("", response_model=list[CardRecord])
def list_cards(store: Store, status: Annotated[ApprovalStatus | None, Query()] = None):
    return learn.list_cards(store, status)


@router.post("/{card_id}/approve", response_model=CardRecord)
def approve_card(card_id: str, body: ApprovalRequest, store: Store, user: Staff):
    try:
        return learn.review_card(store, card_id, signed_by_session(body, user))
    except LookupError as exc:
        raise not_found(f"card draft {card_id}") from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
