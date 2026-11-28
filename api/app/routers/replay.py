from fastapi import APIRouter, HTTPException, status

from app import fixtures
from app.contracts import ReplayCommand, ReplayState
from app.routers._stub import require_fixtures

router = APIRouter(prefix="/replay", tags=["engine"])

_state: ReplayState | None = None


def _current() -> ReplayState:
    global _state
    if _state is None:
        _state = fixtures.replay().model_copy(deep=True)
    return _state


@router.get("", response_model=ReplayState)
def get_replay():
    # TODO(E3/E4): replay clock and situation events from the data pack.
    require_fixtures("E4")
    return _current()


@router.post("", response_model=ReplayState)
def post_replay(body: ReplayCommand):
    # TODO(E4): jumping or firing must run the same pipeline as live input.
    require_fixtures("E4")
    state = _current()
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
