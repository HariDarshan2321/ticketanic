"""Radar: open cases at time t, split above (a guest wrote) and below (predicted)."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query

from app.auth.session import STAFF_ONLY
from app.contracts import CaseSummary, RadarResponse
from app.contracts.common import Ts
from app.engine.cases import cases_at, masked, summary
from app.engine.fixture_state import get_fixture_state
from app.settings import get_settings

router = APIRouter(tags=["engine"], dependencies=STAFF_ONLY)


@router.get("/radar", response_model=RadarResponse)
def get_radar(t: Annotated[Ts | None, Query(description="Replay time.")] = None):
    if get_settings().use_fixtures:
        fx = get_fixture_state()
        at = t or fx.t
        return _radar(at, [summary(masked(c)) for c in fx.cases(at) if c.status == "open"])
    from app.engine.clock import get_clock

    clock = get_clock()
    clock.refresh()
    at = t or clock.state().t
    open_cases = [summary(masked(c)) for c in cases_at(clock.store, at) if c.status == "open"]
    return _radar(at, open_cases)


def _radar(at: datetime, open_cases: list[CaseSummary]) -> RadarResponse:
    order = {"urgent": 0, "high": 1, "medium": 2, "low": 3}
    open_cases.sort(key=lambda c: (order[c.priority], c.due_at or at, c.case_id))
    return RadarResponse(
        t=at,
        above=[c for c in open_cases if c.lane == "above"],
        below=[c for c in open_cases if c.lane == "below"],
    )
