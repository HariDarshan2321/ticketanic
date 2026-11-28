import re

import pytest

from app.engine import clock as clock_module
from app.engine.clock import ReplayClock
from app.engine.pipeline import run_pipeline


@pytest.fixture
def real(store, pack, no_fixtures, monkeypatch):
    from app.engine.actions import drain_field_events
    from app.engine.pipeline import timers

    clock = ReplayClock(store, pack, pipeline=run_pipeline, timers=timers, drain=drain_field_events)
    monkeypatch.setattr(clock_module, "get_clock", lambda: clock)
    return clock


def test_radar_shows_the_studio_case_from_the_data_pack(client, real):
    body = client.get("/radar").json()
    assert body["t"].startswith("2026-11-28T10:00")
    studio = [c for c in body["below"] if c["scope_ids"] == ["rsv-198d6c3f0eda"]]
    assert len(studio) == 1
    assert studio[0]["owner"]["team"] == "property_management_de"
    assert studio[0]["card_id"] == "lock_battery_before_arrival"


def _lock_case(client) -> str:
    below = client.get("/radar").json()["below"]
    return next(c["case_id"] for c in below if c["card_id"] == "lock_battery_before_arrival")


def test_case_detail_and_sources_mask_codes(client, real):
    case_id = _lock_case(client)
    case = client.get(f"/cases/{case_id}")
    assert case.status_code == 200
    assert len(case.json()["evidence"]) >= 5
    unit = client.get("/sources/units.json/unt-04d1cfc2733a").json()
    text = str(unit["record"])
    assert "2580" not in text and not re.search(r"(?i)code\D{0,25}\d{4}", text)
    kb = client.get("/sources/knowledge.json/kne-c0ef2ad3446e").json()
    assert "1937" not in str(kb["record"])
    msg = client.get("/sources/conversations.json/cef43db6-1772-4cd6-a69d-95636c129132").json()
    assert "081441" not in str(msg["record"])
    history = str(client.get(f"/cases/{case_id}").json()["history"])
    assert "1937" not in history and "2580" not in history


def test_replay_jump_and_unknown_case(client, real):
    state = client.post("/replay", json={"t": "2026-11-28T23:59:00+01:00"}).json()
    assert state["t"].startswith("2026-11-28T23:59")
    assert any(e["fired"] for e in state["events"])
    assert client.get("/cases/c-000000000000").status_code == 404
    assert client.post("/replay", json={"fire": "nope"}).status_code == 400


def test_dispatch_escalate_close_over_http(client, real):
    case_id = _lock_case(client)
    sent = client.post(f"/cases/{case_id}/dispatch", json={})
    assert sent.status_code == 200 and sent.json()["mocked"] is True
    escalated = client.post(f"/cases/{case_id}/escalate", json={"reason": "does not answer"})
    assert escalated.json()["owner"]["team"] == "property_management_lead"
    closed = client.post(
        f"/cases/{case_id}/close", json={"reason": "batteries changed", "close_as": "prevented"}
    )
    assert closed.json()["status"] == "prevented"
    assert client.post(f"/cases/{case_id}/close", json={"reason": "again"}).status_code == 409
    assert case_id not in {c["case_id"] for c in client.get("/radar").json()["below"]}
