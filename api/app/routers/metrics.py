"""GET /ops/metrics: case flow numbers plus a read-only ClickHouse panel."""

import asyncio
import logging
import statistics
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter

from app.auth.session import STAFF_ONLY
from app.contracts import CardCount, CaseFlowMetrics, ClickHousePanel, ClickHouseQuery, OpsMetrics
from app.contracts.common import BERLIN
from app.db.client import connect
from app.engine.fixture_state import get_fixture_state
from app.settings import get_settings

router = APIRouter(prefix="/ops", tags=["engine"], dependencies=STAFF_ONLY)
log = logging.getLogger("ticketanic.metrics")

CLICKHOUSE_TIMEOUT_S = 2.0
PREVIEW_ROWS = 12
OWNER_TYPES = ("assigned", "accepted")

PANEL_QUERIES: tuple[tuple[str, str], ...] = (
    (
        "Rows per table",
        "SELECT 'events' AS table, count() AS rows FROM events\n"
        "UNION ALL SELECT 'facts', count() FROM facts\n"
        "UNION ALL SELECT 'case_events', count() FROM case_events\n"
        "UNION ALL SELECT 'kb_revisions', count() FROM kb_revisions",
    ),
    (
        "Events by kind",
        "SELECT kind, count() AS events FROM events GROUP BY kind ORDER BY events DESC",
    ),
    (
        "Case events by type",
        "SELECT type, count() AS case_events FROM case_events "
        "GROUP BY type ORDER BY case_events DESC",
    ),
)

# Absent timestamps come back as the epoch (0 ms); toUnixTimestamp64Milli keeps them cheap to test.
CASE_TIMES_SQL = """
SELECT
  case_id,
  toUnixTimestamp64Milli(minIf(ts, type = 'opened')) AS signal_ms,
  toUnixTimestamp64Milli(minIf(ts, type IN ('assigned', 'accepted'))) AS owner_ms,
  toUnixTimestamp64Milli(minIf(ts, type = 'closed')) AS fixed_ms,
  toUnixTimestamp64Milli(minIf(ts, type = 'guest_told')) AS told_ms,
  argMaxIf(JSONExtractString(data, 'close_as'), (ts, seq), type = 'closed') AS close_as,
  argMinIf(JSONExtractString(data, 'card_id'), (ts, seq), type = 'opened') AS card_id,
  argMinIf(JSONExtractString(data, 'lane'), (ts, seq), type = 'opened') AS lane
FROM case_events WHERE ts <= {t:DateTime64(3)}
GROUP BY case_id HAVING countIf(type = 'opened') > 0
"""


@dataclass(frozen=True)
class CaseTimes:
    card_id: str | None
    signal: datetime
    owner: datetime | None
    fixed: datetime | None
    told: datetime | None
    status: str
    lane: str = "below"


def _minutes(start: datetime, end: datetime | None) -> float | None:
    return None if end is None else (end - start).total_seconds() / 60


def _median(values: Iterable[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return round(statistics.median(present), 1) if present else None


def _same_day(case: CaseTimes) -> bool:
    return case.fixed is not None and (
        case.signal.astimezone(BERLIN).date() == case.fixed.astimezone(BERLIN).date()
    )


def summarise(cases: list[CaseTimes], as_of: datetime) -> CaseFlowMetrics:
    status = Counter(c.status for c in cases)
    reported = [c for c in cases if c.lane == "above"]
    reported_fixed = [c for c in reported if c.status == "closed"]
    same_day = sum(_same_day(c) for c in reported_fixed)
    below = [c for c in cases if c.lane != "above"]
    by_card = Counter(c.card_id for c in cases)
    return CaseFlowMetrics(
        as_of=as_of,
        open=status["open"],
        closed=status["closed"],
        prevented=status["prevented"],
        guest_told=sum(c.told is not None for c in cases),
        median_minutes_to_owner=_median(_minutes(c.signal, c.owner) for c in cases),
        median_minutes_to_fixed=_median(_minutes(c.signal, c.fixed) for c in cases),
        reported_total=len(reported),
        reported_same_day=same_day,
        reported_same_day_pct=round(100 * same_day / len(reported), 1) if reported else None,
        median_minutes_report_to_fix=_median(_minutes(c.signal, c.fixed) for c in reported_fixed),
        prevented_below_water=sum(c.status == "prevented" for c in below),
        below_water_open=sum(c.status == "open" for c in below),
        by_card=[CardCount(card_id=k, cases=n) for k, n in by_card.most_common()],
    )


def _fixture_flow() -> CaseFlowMetrics:
    state = get_fixture_state()
    times: list[CaseTimes] = []
    for case in state.cases():
        first = {}
        for e in case.history:
            first.setdefault(e.type, e.ts)
        owner = [first[t] for t in OWNER_TYPES if t in first]
        times.append(
            CaseTimes(
                card_id=case.card_id,
                signal=first["opened"],
                owner=min(owner) if owner else None,
                fixed=first.get("closed"),
                told=first.get("guest_told"),
                status=case.status,
                lane=case.lane,
            )
        )
    return summarise(times, state.t)


def _ms(value: int) -> datetime | None:
    return datetime.fromtimestamp(value / 1000, UTC) if value else None


def _real_flow() -> CaseFlowMetrics:
    from app.engine.clock import get_clock

    clock = get_clock()
    clock.refresh()
    at = clock.state().t
    times = [
        CaseTimes(
            card_id=r["card_id"] or None,
            signal=_ms(r["signal_ms"]) or at,
            owner=_ms(r["owner_ms"]),
            fixed=_ms(r["fixed_ms"]),
            told=_ms(r["told_ms"]),
            status=(r["close_as"] or "closed") if r["fixed_ms"] else "open",
            lane=r["lane"] or "below",
        )
        for r in clock.store.query(CASE_TIMES_SQL, {"t": at})
    ]
    return summarise(times, at)


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _run_panel() -> ClickHousePanel:
    s = get_settings()
    client = connect(s, connect_timeout=2, timeout=int(CLICKHOUSE_TIMEOUT_S))
    queries = []
    for label, sql in PANEL_QUERIES:
        res = client.query(sql, settings={"max_execution_time": CLICKHOUSE_TIMEOUT_S})
        summary = res.summary
        elapsed_ns = summary.get("elapsed_ns")
        read_rows = summary.get("read_rows")
        queries.append(
            ClickHouseQuery(
                label=label,
                sql=sql,
                rows=len(res.result_rows),
                read_rows=int(read_rows) if read_rows is not None else None,
                elapsed_ms=round(int(elapsed_ns) / 1e6, 2) if elapsed_ns is not None else None,
                result=[[_text(v) for v in row] for row in res.result_rows[:PREVIEW_ROWS]],
            )
        )
    return ClickHousePanel(status="connected", queries=queries)


async def _panel() -> ClickHousePanel:
    try:
        async with asyncio.timeout(CLICKHOUSE_TIMEOUT_S * len(PANEL_QUERIES)):
            return await asyncio.to_thread(_run_panel)
    except Exception as exc:
        log.warning("metrics clickhouse panel failed: %s", type(exc).__name__)
        return ClickHousePanel(status="not_connected")


@router.get("/metrics", response_model=OpsMetrics)
async def ops_metrics() -> OpsMetrics:
    flow = _fixture_flow if get_settings().use_fixtures else _real_flow
    cases, panel = await asyncio.gather(asyncio.to_thread(flow), _panel())
    return OpsMetrics(cases=cases, clickhouse=panel)
