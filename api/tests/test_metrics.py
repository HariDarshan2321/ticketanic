import json
import statistics
from datetime import datetime

import pytest

from app.engine import clock as clock_module
from app.engine.clock import ReplayClock
from app.engine.pipeline import run_pipeline
from app.fixtures import FIXTURE_DIR
from app.loader.pack import read_pack
from app.settings import get_settings
from tests.engine.clickhouse import _connect, ch_admin, loaded_store, pack  # noqa: F401


def _raw_cases() -> list[dict]:
    return json.loads((FIXTURE_DIR / "cases.json").read_text())


def _minutes(case: dict, types: tuple[str, ...]) -> float | None:
    stamps = {}
    for e in case["history"]:
        stamps.setdefault(e["type"], datetime.fromisoformat(e["ts"]))
    ends = [stamps[t] for t in types if t in stamps]
    return (min(ends) - stamps["opened"]).total_seconds() / 60 if ends else None


@pytest.fixture
def dead_clickhouse(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CLICKHOUSE_HOST", "127.0.0.1")
    monkeypatch.setenv("CLICKHOUSE_PORT", "1")
    monkeypatch.setenv("CLICKHOUSE_SECURE", "false")
    get_settings.cache_clear()


def test_requires_session(anon):
    assert anon.get("/ops/metrics").status_code == 401


def test_fixture_flow_matches_fixture_data(client, dead_clickhouse):
    raw = _raw_cases()
    owner = [m for c in raw if (m := _minutes(c, ("assigned", "accepted"))) is not None]
    body = client.get("/ops/metrics").json()["cases"]

    assert body["open"] == sum(c["status"] == "open" for c in raw)
    assert body["closed"] == sum(c["status"] == "closed" for c in raw)
    assert body["prevented"] == sum(c["status"] == "prevented" for c in raw)
    assert body["median_minutes_to_owner"] == pytest.approx(statistics.median(owner), abs=0.1)
    assert body["median_minutes_to_fixed"] is None
    by_card = {r["card_id"]: r["cases"] for r in body["by_card"]}
    assert sum(by_card.values()) == len(raw)
    assert by_card.get("lock_battery_before_arrival") == 1


def test_fixture_flow_counts_a_close(client, dead_clickhouse):
    case_id = _raw_cases()[1]["case_id"]
    closed = client.post(f"/cases/{case_id}/close", json={"reason": "x", "close_as": "prevented"})
    assert closed.status_code == 200
    body = client.get("/ops/metrics").json()["cases"]
    assert body["prevented"] == 1
    assert body["median_minutes_to_fixed"] is not None


def test_clickhouse_down_is_not_connected(client, dead_clickhouse):
    res = client.get("/ops/metrics")
    assert res.status_code == 200
    assert res.json()["clickhouse"] == {"status": "not_connected", "queries": []}
    assert "127.0.0.1" not in res.text


def test_real_mode_against_loaded_pack(client, loaded_store, no_fixtures, monkeypatch):  # noqa: F811
    replay = ReplayClock(loaded_store, read_pack(get_settings().data_dir), pipeline=run_pipeline)
    monkeypatch.setattr(clock_module, "_clock", replay)
    monkeypatch.setenv("CLICKHOUSE_HOST", "localhost")
    monkeypatch.setenv("CLICKHOUSE_PORT", "8123")
    monkeypatch.setenv("CLICKHOUSE_SECURE", "false")
    monkeypatch.setenv("CLICKHOUSE_DATABASE", loaded_store.client.database)
    get_settings.cache_clear()

    client.get("/ops/metrics")  # the first read refreshes the clock and derives facts
    body = client.get("/ops/metrics").json()
    admin = _connect(loaded_store.client.database)
    opened = admin.command("SELECT uniqExactIf(case_id, type = 'opened') FROM case_events")
    cases = body["cases"]
    assert cases["open"] + cases["closed"] + cases["prevented"] == opened

    panel = body["clickhouse"]
    assert panel["status"] == "connected"
    by_label = {q["label"]: q for q in panel["queries"]}
    counts = {t: int(n) for t, n in by_label["Rows per table"]["result"]}
    assert counts["events"] == admin.command("SELECT count() FROM events") > 0
    assert counts["facts"] == admin.command("SELECT count() FROM facts")
    assert all(q["elapsed_ms"] is not None and q["rows"] > 0 for q in panel["queries"])
