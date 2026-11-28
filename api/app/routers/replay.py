"""Replay clock: read and move the clock, play or pause, fire conditional events."""

from fastapi import APIRouter, HTTPException, status

from app.auth.session import STAFF_ONLY
from app.contracts import ReplayCommand, ReplayState
from app.engine.fixture_state import FixtureError, get_fixture_state
from app.settings import get_settings

router = APIRouter(prefix="/replay", tags=["engine"], dependencies=STAFF_ONLY)


def _fixture_command(body: ReplayCommand) -> ReplayState:
    try:
        return get_fixture_state().command(body)
    except FixtureError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc


@router.get("", response_model=ReplayState)
def get_replay():
    if get_settings().use_fixtures:
        return get_fixture_state().replay()
    from app.engine.clock import get_clock

    clock = get_clock()
    clock.refresh()
    return clock.state()


@router.post("", response_model=ReplayState)
def post_replay(body: ReplayCommand):
    if get_settings().use_fixtures:
        return _fixture_command(body)
    from app.engine.clock import get_clock

    clock = get_clock()
    state = clock.state()
    if body.fire is not None:
        try:
            state = clock.fire(body.fire)
        except ValueError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    if body.t is not None:
        state = clock.set(body.t)
    if body.play is not None:
        state = clock.play(body.play)
    return state
