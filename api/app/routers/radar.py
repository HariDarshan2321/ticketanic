from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query

from app import fixtures
from app.contracts import RadarResponse
from app.routers._stub import require_fixtures
from app.settings import SNAPSHOT_AT

router = APIRouter(tags=["engine"])


@router.get("/radar", response_model=RadarResponse)
def get_radar(t: Annotated[datetime | None, Query(description="Replay time.")] = None):
    # TODO(E11): open cases at t from case_events instead of fixtures.
    require_fixtures("E11")
    cases = fixtures.summaries()
    return RadarResponse(
        t=t or SNAPSHOT_AT,
        above=[c for c in cases if c.lane == "above"],
        below=[c for c in cases if c.lane == "below"],
    )
