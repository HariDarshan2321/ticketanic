"""GET /health: liveness plus dependency checks that never echo a secret."""

import asyncio
import logging

from fastapi import APIRouter
from pydantic import Field

from app.contracts import Health
from app.db.client import connect
from app.settings import get_settings

router = APIRouter(tags=["meta"])
log = logging.getLogger("ticketanic.health")

VERSION = "0.1.0"
CLICKHOUSE_TIMEOUT_S = 2.0


class HealthReport(Health):
    checks: dict[str, str] = Field(
        default_factory=dict, description="Dependency name -> present/missing/ok/down/mocked."
    )


async def _clickhouse() -> str:
    if get_settings().use_fixtures:
        return "skipped (fixtures)"
    try:
        async with asyncio.timeout(CLICKHOUSE_TIMEOUT_S):
            ok = await asyncio.to_thread(lambda: connect(get_settings()).ping())
    except Exception as exc:
        log.warning("health clickhouse ping failed: %s", type(exc).__name__)
        return "down"
    return "ok" if ok else "down"


@router.get("/health", response_model=HealthReport)
async def health() -> HealthReport:
    s = get_settings()
    checks = {
        "gemini_key": "present" if s.gemini_api_key.get_secret_value() else "missing",
        "gradium_key": "present" if s.gradium_api_key.get_secret_value() else "missing",
        "vonage": "mocked" if s.vonage_mock else "real",
        "clickhouse": await _clickhouse(),
    }
    return HealthReport(status="ok", use_fixtures=s.use_fixtures, version=VERSION, checks=checks)
