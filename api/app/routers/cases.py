"""Cases: read (fixtures or ClickHouse), dispatch, escalate and close (E7, E8)."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.auth.session import STAFF_ONLY
from app.contracts import (
    Case,
    CloseRequest,
    DispatchRequest,
    DispatchResponse,
    EscalateRequest,
    VerifyFixRequest,
)
from app.contracts.common import Ts
from app.engine.fixture_state import get_fixture_state
from app.engine.guest_message import with_guest_message
from app.routers._stub import not_found
from app.settings import get_settings

router = APIRouter(prefix="/cases", tags=["engine"], dependencies=STAFF_ONLY)


def _fixture(case_id: str, action) -> Case:
    from app.engine.fixture_state import FixtureError

    try:
        return action(get_fixture_state())
    except KeyError as exc:
        raise not_found(f"case {case_id}") from exc
    except FixtureError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.get("/{case_id}", response_model=Case)
def get_case(case_id: str, t: Annotated[Ts | None, Query()] = None):
    if get_settings().use_fixtures:
        found = get_fixture_state().case(case_id, t)
        if found is None:
            raise not_found(f"case {case_id}")
        return found
    from app.engine.cases import fold, history, masked
    from app.engine.clock import get_clock

    clock = get_clock()
    clock.refresh()
    at = t or clock.state().t
    found = fold(history(clock.store, at, case_id).get(case_id, []))
    if found is None:
        raise not_found(f"case {case_id}")
    # TODO(E11): unmask codes for roles that may see them.
    return with_guest_message(clock.store, masked(found), at)


def _real(case_id: str, action):
    from app.engine.actions import ActionError
    from app.engine.cases import masked
    from app.engine.clock import get_clock

    clock = get_clock()
    clock.refresh()
    with clock.lock:
        try:
            result = action(clock.store, case_id, clock.t)
        except KeyError as exc:
            raise not_found(f"case {case_id}") from exc
        except ActionError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        clock.pipeline(clock.store, clock.t)
    if isinstance(result, tuple):
        return (masked(result[0]), *result[1:])
    return masked(result)


@router.post("/{case_id}/dispatch", response_model=DispatchResponse)
def dispatch(case_id: str, body: DispatchRequest):
    if not get_settings().use_fixtures:
        from app.engine import actions

        case, message_id, mocked = _real(
            case_id, lambda s, cid, t: actions.dispatch(s, cid, t, body.step_id, body.to_person)
        )
        return DispatchResponse(case=case, message_id=message_id, mocked=mocked)
    case = _fixture(case_id, lambda fx: fx.dispatch(case_id, body.step_id, body.to_person))
    return DispatchResponse(case=case, message_id=f"fixture-{case.history[-1].seq}", mocked=True)


@router.post("/{case_id}/escalate", response_model=Case)
def escalate(case_id: str, body: EscalateRequest):
    if not get_settings().use_fixtures:
        from app.engine import actions

        return _real(case_id, lambda s, cid, t: actions.escalate(s, cid, t, body.reason))
    return _fixture(case_id, lambda fx: fx.escalate(case_id, body.reason))


@router.post("/{case_id}/close", response_model=Case)
def close(case_id: str, body: CloseRequest):
    if not get_settings().use_fixtures:
        from app.engine import actions

        # TODO(A11): draft a card from the case events when card_id is null.
        return _real(
            case_id,
            lambda s, cid, t: actions.close(s, cid, t, body.reason, body.close_as, "staff"),
        )
    return _fixture(case_id, lambda fx: fx.close(case_id, body.reason, body.close_as))


@router.post("/{case_id}/verify", response_model=Case)
def verify(case_id: str, body: VerifyFixRequest):
    if not get_settings().use_fixtures:
        from app.engine import actions

        return _real(
            case_id, lambda s, cid, t: actions.verify(s, cid, t, body.guest_informed, "staff")
        )
    return _fixture(case_id, lambda fx: fx.verify(case_id, body.guest_informed))
