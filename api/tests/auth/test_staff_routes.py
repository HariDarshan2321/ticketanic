import pytest
from starlette.websockets import WebSocketDisconnect as Closed

from app.auth import session
from app.auth import verify as two_factor
from app.auth.staff import staff_user

RSV = "rsv-3eeb36b503f1"
STAFF_CALLS = [
    ("GET", "/auth/me", None),
    ("POST", "/auth/live-ticket", None),
    ("GET", "/radar", None),
    ("GET", "/replay", None),
    ("POST", "/replay", {"t": "2026-11-28T23:59:00+01:00"}),
    ("GET", "/cases/c-7d1e2a90b4c3", None),
    ("POST", "/cases/c-7d1e2a90b4c3/close", {"reason": "x", "close_as": "prevented"}),
    ("GET", "/sources/smart_locks.json/sml-a8eb8ee4c426", None),
    ("GET", "/kb", None),
    ("POST", "/kb/kne-4ce8284acf81/approve", {"action": "approve", "approver": "Mallory"}),
    ("GET", "/cards", None),
    ("POST", "/cards/heating_failure_own_boiler/approve", {"action": "approve", "approver": "M"}),
    ("GET", "/voice/token", None),
]


@pytest.mark.parametrize(("method", "path", "body"), STAFF_CALLS, ids=lambda v: str(v)[:40])
def test_staff_route_needs_session(anon, method, path, body):
    assert anon.request(method, path, json=body).status_code == 401


@pytest.mark.parametrize(("method", "path", "body"), STAFF_CALLS, ids=lambda v: str(v)[:40])
def test_staff_route_with_session(client, method, path, body):
    assert client.request(method, path, json=body).status_code == 200


def test_forged_cookie_is_refused(anon):
    anon.cookies.set(session.SESSION_COOKIE, "eyJuYW1lIjoiTSJ9.deadbeef")
    assert anon.get("/radar").status_code == 401


def test_live_ticket_is_not_a_session(anon):
    anon.cookies.set(session.SESSION_COOKIE, session.live_ticket(staff_user()))
    assert anon.get("/radar").status_code == 401


def test_public_routes_stay_open(anon):
    assert anon.get("/health").status_code == 200
    assert anon.post("/chat/rsv-3eeb36b503f1", json={"text": "Any news?"}).status_code == 200


def test_approver_comes_from_session(client):
    body = {"action": "approve", "approver": "Mallory"}
    response = client.post("/kb/kne-4ce8284acf81/approve", json=body)
    assert response.json()["approved_by"] == staff_user().name


def test_me_and_logout(client):
    assert client.get("/auth/me").json() == staff_user().model_dump()
    response = client.post("/auth/logout")
    assert response.status_code == 200
    assert session.SESSION_COOKIE not in response.cookies or not response.cookies.get(
        session.SESSION_COOKIE
    )


def test_fixture_code_refused_outside_fixture_mode(anon, no_fixtures):
    assert not two_factor.fixture_mode()
    response = anon.post("/auth/verify", json={"request_id": "mock-1", "code": "123456"})
    assert response.status_code in (401, 503)
    assert not two_factor.check("mock-1", two_factor.MOCK_CODE)


def test_fixture_code_refused_when_vonage_is_real(monkeypatch):
    monkeypatch.setattr(two_factor, "mocked", lambda: False)
    assert not two_factor.fixture_mode()


def test_security_headers(anon):
    headers = anon.get("/health").headers
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert "max-age" in headers["strict-transport-security"]
    assert headers["referrer-policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in headers["content-security-policy"]


def test_cors_allows_only_web_origin(anon):
    ok = anon.options(
        "/health",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    assert ok.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert ok.headers["access-control-allow-credentials"] == "true"
    bad = anon.options(
        "/health",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in bad.headers


def test_live_assist_needs_ticket(anon):
    with pytest.raises(Closed), anon.websocket_connect(f"/live/{RSV}?mode=assist") as ws:
        ws.receive_json()


def test_live_bad_ticket_refused(anon):
    with pytest.raises(Closed), anon.websocket_connect(f"/live/{RSV}?ticket=nope") as ws:
        ws.receive_json()


def test_live_assist_with_ticket(anon):
    ticket = session.live_ticket(staff_user())
    with anon.websocket_connect(f"/live/rsv-3eeb36b503f1?mode=assist&ticket={ticket}") as ws:
        assert ws.receive_json() == {"type": "mode", "mode": "assist"}
