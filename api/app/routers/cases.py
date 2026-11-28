"""Read a case (fixtures or ClickHouse); case actions are fixture-only until E7/E8."""

from typing import Annotated

from fastapi import APIRouter, Query

from app import fixtures
from app.contracts import (
    Case,
    CaseEvent,
    CloseRequest,
    DispatchRequest,
    DispatchResponse,
    EscalateRequest,
    Owner,
)
from app.contracts.common import Ts
from app.routers._stub import not_found, require_fixtures
from app.settings import SNAPSHOT_AT, get_settings

router = APIRouter(prefix="/cases", tags=["engine"])


def _fixture_case(case_id: str) -> Case:
    found = fixtures.case(case_id)
    if found is None:
        raise not_found(f"case {case_id}")
    return found.model_copy(deep=True)


def _append(case: Case, type_: str, data: dict, actor: str) -> None:
    seq = max((e.seq for e in case.history), default=0) + 1
    case.history.append(
        CaseEvent(case_id=case.case_id, ts=SNAPSHOT_AT, seq=seq, type=type_, data=data, actor=actor)
    )


@router.get("/{case_id}", response_model=Case)
def get_case(case_id: str, t: Annotated[Ts | None, Query()] = None):
    if get_settings().use_fixtures:
        return _fixture_case(case_id)
    from app.engine.cases import fold, history, masked
    from app.engine.clock import get_clock

    clock = get_clock()
    clock.ensure_started()
    at = t or clock.state().t
    found = fold(history(clock.store, at, case_id).get(case_id, []))
    if found is None:
        raise not_found(f"case {case_id}")
    # TODO(E11): unmask codes for roles that may see them.
    return masked(found)


@router.post("/{case_id}/dispatch", response_model=DispatchResponse)
def dispatch(case_id: str, body: DispatchRequest):
    # TODO(E7+A4): send the current step via Vonage WhatsApp and write `dispatched`.
    require_fixtures("E7/A4")
    case = _fixture_case(case_id)
    step = next((s for s in case.steps if s.id == body.step_id), case.steps[0])
    step.state = "sent"
    to = body.to_person or case.owner.person
    _append(case, "dispatched", {"step_id": step.id, "to": to, "channel": "whatsapp"}, "staff")
    return DispatchResponse(case=case, message_id="fixture-msg-1", mocked=True)


@router.post("/{case_id}/escalate", response_model=Case)
def escalate(case_id: str, body: EscalateRequest):
    # TODO(E8): move owner per the card's escalate_when and write `escalated`.
    require_fixtures("E8")
    case = _fixture_case(case_id)
    previous = case.owner.person
    case.owner = Owner(team="property_management_lead")
    _append(case, "escalated", {"from": previous, "reason": body.reason}, "staff")
    return case


@router.post("/{case_id}/close", response_model=Case)
def close(case_id: str, body: CloseRequest):
    # TODO(E7): write `closed`; trigger card learning (A11) when card_id is null.
    require_fixtures("E7")
    case = _fixture_case(case_id)
    case.status = body.close_as
    _append(case, "closed", {"reason": body.reason, "close_as": body.close_as}, "staff")
    return case
