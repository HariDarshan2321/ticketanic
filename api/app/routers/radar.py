"""Radar: open cases at time t, split above (a guest wrote) and below (predicted)."""

from typing import Annotated

from fastapi import APIRouter, Query

from app import fixtures
from app.auth.session import STAFF_ONLY
from app.contracts import RadarResponse
from app.contracts.common import Ts
from app.settings import SNAPSHOT_AT, get_settings

router = APIRouter(tags=["engine"], dependencies=STAFF_ONLY)


@router.get("/radar", response_model=RadarResponse)
def get_radar(t: Annotated[Ts | None, Query(description="Replay time.")] = None):
    if get_settings().use_fixtures:
        cases = fixtures.summaries()
        return RadarResponse(
            t=t or SNAPSHOT_AT,
            above=[c for c in cases if c.lane == "above"],
            below=[c for c in cases if c.lane == "below"],
        )
    from app.engine.cases import cases_at, masked, summary
    from app.engine.clock import get_clock

    clock = get_clock()
    clock.refresh()
    at = t or clock.state().t
    open_cases = [summary(masked(c)) for c in cases_at(clock.store, at) if c.status == "open"]
    order = {"urgent": 0, "high": 1, "medium": 2, "low": 3}
    open_cases.sort(key=lambda c: (order[c.priority], c.due_at or at, c.case_id))
    return RadarResponse(
        t=at,
        above=[c for c in open_cases if c.lane == "above"],
        below=[c for c in open_cases if c.lane == "below"],
    )
