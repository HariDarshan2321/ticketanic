import asyncio

import pytest

from app import fixtures
from app.agent.context import get_context_provider
from app.engine import fixture_state
from app.engine.fixture_state import get_fixture_state


def _open_case() -> tuple[str, str]:
    case = next(c for c in fixtures.cases() if c.status == "open" and c.scope_ids)
    return case.case_id, case.scope_ids[0]


def test_dispatch_persists_new_owner(client):
    case_id, _ = _open_case()
    step_id = fixtures.case(case_id).steps[0].id
    r = client.post(f"/cases/{case_id}/dispatch", json={"step_id": step_id, "to_person": "Ada"})
    assert r.status_code == 200
    got = client.get(f"/cases/{case_id}").json()
    assert got["owner"]["person"] == "Ada"
    assert next(s for s in got["steps"] if s["id"] == step_id)["state"] == "sent"


def test_escalate_and_close_persist(client):
    case_id, _ = _open_case()
    client.post(f"/cases/{case_id}/escalate", json={"reason": "no answer"})
    assert client.get(f"/cases/{case_id}").json()["owner"]["team"] == "property_management_lead"
    client.post(f"/cases/{case_id}/close", json={"reason": "fixed", "close_as": "closed"})
    assert client.get(f"/cases/{case_id}").json()["status"] == "closed"
    radar = client.get("/radar").json()
    assert case_id not in {c["case_id"] for c in radar["above"] + radar["below"]}
    assert client.post(f"/cases/{case_id}/close", json={"reason": "x"}).status_code == 409


def test_play_advances_t(client, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(fixture_state.time, "monotonic", lambda: now[0])
    start = client.get("/replay").json()["t"]
    assert client.post("/replay", json={"play": True}).json()["playing"] is True
    now[0] += 10
    state = client.get("/replay").json()
    assert state["t"] > start


def test_input_changes_a_case(client):
    case_id, entity = _open_case()
    r = client.post("/input", json={"kind": "note", "entity_id": entity, "text": "Heater is off"})
    assert case_id in r.json()["cases_changed"]
    evidence = client.get(f"/cases/{case_id}").json()["evidence"]
    assert any(e["label"] == "Heater is off" for e in evidence)


def test_agent_opened_case_on_radar(client):
    provider = get_context_provider()
    data = {
        "title": "Guest reports: no hot water",
        "lane": "above",
        "scope": "reservation",
        "scope_ids": ["rsv-new"],
        "steps": [],
    }
    asyncio.run(provider.add_case_event("c-agent-1", "opened", data, "guest_agent"))
    radar = client.get("/radar").json()
    assert "c-agent-1" in {c["case_id"] for c in radar["above"]}
    assert client.get("/cases/c-agent-1").status_code == 200


def test_reset_restores(client):
    case_id, _ = _open_case()
    original = fixtures.case(case_id).owner.team
    start = get_fixture_state().replay().start
    client.post("/replay", json={"t": "2026-11-28T12:00:00+01:00"})
    client.post(f"/cases/{case_id}/escalate", json={"reason": "x"})
    client.post("/replay", json={"t": start.isoformat()})
    assert client.get(f"/cases/{case_id}").json()["owner"]["team"] == original
    assert client.get("/replay").json()["t"].startswith("2026-11-28T10:00")


@pytest.mark.parametrize("t", ["2026-11-28T12:00:00+01:00"])
def test_rewind_drops_later_events(client, t):
    case_id, _ = _open_case()
    client.post("/replay", json={"t": "2026-11-28T14:00:00+01:00"})
    client.post(f"/cases/{case_id}/escalate", json={"reason": "x"})
    client.post("/replay", json={"t": t})
    assert client.get(f"/cases/{case_id}").json()["owner"]["team"] != "property_management_lead"


def test_verify_needs_a_reported_fix_then_closes(client):
    case_id, _ = _open_case()
    assert client.post(f"/cases/{case_id}/verify", json={}).status_code == 409
    state = get_fixture_state()
    state.append(case_id, "fix_reported", {"by": "Ada"}, "engine")
    assert client.get(f"/cases/{case_id}").json()["fix_reported_by"] == "Ada"
    done = client.post(f"/cases/{case_id}/verify", json={"guest_informed": True})
    assert done.status_code == 200 and done.json()["status"] in ("closed", "prevented")


def test_verify_records_guest_told_when_staff_told_the_guest(client):
    case = next(c for c in fixtures.cases() if c.status == "open" and c.guest_line)
    get_fixture_state().append(case.case_id, "fix_reported", {"by": "Ada"}, "engine")
    done = client.post(f"/cases/{case.case_id}/verify", json={"guest_informed": True}).json()
    told = [e for e in done["history"] if e["type"] == "guest_told"]
    assert len(told) == 1 and told[0]["data"]["text"] == case.guest_line
