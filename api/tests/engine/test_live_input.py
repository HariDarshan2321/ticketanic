import pytest

from app.engine import clock as clock_module
from app.engine.actions import drain_field_events
from app.engine.clock import ReplayClock
from app.engine.pipeline import run_pipeline, timers

RSV = "rsv-198d6c3f0eda"


@pytest.fixture
def real(store, pack, no_fixtures, monkeypatch):
    clock = ReplayClock(store, pack, pipeline=run_pipeline, timers=timers, drain=drain_field_events)
    monkeypatch.setattr(clock_module, "get_clock", lambda: clock)
    return clock


def _studio(client):
    return [
        c
        for c in client.get("/radar").json()["below"]
        if c["card_id"] == "lock_battery_before_arrival"
    ]


@pytest.mark.parametrize("entity", ["sml-a8eb8ee4c426", "unt-04d1cfc2733a"])
def test_battery_60_removes_the_studio_card(client, real, entity):
    assert _studio(client)
    body = {"kind": "device_value", "entity_id": entity, "attribute": "battery", "value": "60"}
    response = client.post("/input", json=body)
    assert response.status_code == 200, response.text
    assert response.json()["cases_changed"]
    assert _studio(client) == []


def test_guest_message_opens_an_above_case(client, real):
    before = {c["case_id"] for c in client.get("/radar").json()["above"]}
    body = {
        "kind": "guest_message",
        "reservation_id": "rsv-614d8e71fba3",
        "text": "The heater is off",
    }
    assert client.post("/input", json=body).status_code == 200
    after = client.get("/radar").json()["above"]
    new = [c for c in after if c["case_id"] not in before]
    assert [c["scope_ids"] for c in new] == [["rsv-614d8e71fba3"]]


def test_note_and_booking_are_stored(client, real):
    note = client.post(
        "/input", json={"kind": "note", "text": "Called the owner", "entity_id": RSV}
    )
    assert note.json()["event"]["kind"] == "staff_input"
    booking = {
        "kind": "booking",
        "entity_id": "unt-04d1cfc2733a",
        "payload": {"arrival": "2026-11-29", "departure": "2026-12-02", "guests": 2},
    }
    made = client.post("/input", json=booking).json()["event"]
    assert made["kind"] == "booking" and made["payload"]["reservation_id"].startswith("rsv-")
    assert real.store.facts_at(real.now())[(made["payload"]["reservation_id"], "unit")] == (
        "unt-04d1cfc2733a"
    )


def test_bad_input_is_refused(client, real):
    assert client.post("/input", json={"kind": "device_value", "entity_id": "x"}).status_code == 422
    assert client.post("/input", json={"kind": "note"}).status_code == 422


def test_input_while_playing_runs_the_pipeline(client, real):
    wall = [0.0]
    real._wall = lambda: wall[0]
    client.post("/replay", json={"play": True})
    wall[0] = 1.0
    body = {
        "kind": "device_value",
        "entity_id": "sml-a8eb8ee4c426",
        "attribute": "battery",
        "value": "60",
    }
    response = client.post("/input", json=body).json()
    assert response["cases_changed"], "pipeline ran at the input's time"
