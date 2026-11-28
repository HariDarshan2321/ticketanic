"""Replay clock: read and move the clock, play or pause, fire conditional events."""

from fastapi import APIRouter, HTTPException, status

from app import fixtures
from app.auth.session import STAFF_ONLY
from app.contracts import ReplayCommand, ReplayState
from app.settings import get_settings

router = APIRouter(prefix="/replay", tags=["engine"], dependencies=STAFF_ONLY)

_state: ReplayState | None = None


def _fixture_state() -> ReplayState:
    global _state
    if _state is None:
        _state = fixtures.replay().model_copy(deep=True)
    return _state


def _fixture_command(body: ReplayCommand) -> ReplayState:
    state = _fixture_state()
    if body.t is not None:
        state.t = body.t
        for event in state.events:
            event.fired = event.fired or (not event.conditional and event.at <= body.t)
    if body.play is not None:
        state.playing = body.play
    if body.fire is not None:
        event = next((e for e in state.events if e.event_id == body.fire), None)
        if event is None or not event.conditional:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "fire needs a conditional event_id")
        event.fired = True
    return state


@router.get("", response_model=ReplayState)
def get_replay():
    if get_settings().use_fixtures:
        return _fixture_state()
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
