import pytest
from fastapi.routing import APIRoute, APIWebSocketRoute
from pydantic import TypeAdapter

from app.auth import guest_link
from app.main import ROUTERS, app
from scripts.dump_openapi import OUT, render

S02 = "c-7d1e2a90b4c3"
ANNA = "rsv-3eeb36b503f1"
GUEST = "{guest}"


def _guest_token() -> str:
    return guest_link.sign(ANNA, 4_102_444_800)


# Multipart upload and binary photo routes; covered in tests/agent/test_guest_link.py.
NON_JSON_ROUTES = {
    ("POST", "/g/{token}/report"),
    ("GET", "/guest-photos/{photo_id}"),
    ("GET", "/auth/demo"),
    ("GET", "/auth/jury"),
}

CALLS = [
    ("GET", "/health", None),
    ("GET", "/radar", None),
    ("GET", "/radar?t=2026-11-28T23:00:00%2B01:00", None),
    ("GET", f"/cases/{S02}", None),
    ("POST", f"/cases/{S02}/dispatch", {}),
    ("POST", f"/cases/{S02}/escalate", {"reason": "does not answer"}),
    ("POST", f"/cases/{S02}/close", {"reason": "batteries changed", "close_as": "prevented"}),
    ("GET", "/sources/smart_locks.json/sml-a8eb8ee4c426", None),
    (
        "POST",
        "/input",
        {
            "kind": "device_value",
            "entity_id": "sml-a8eb8ee4c426",
            "attribute": "battery",
            "value": "60",
        },
    ),
    ("GET", "/replay", None),
    ("POST", "/replay", {"t": "2026-11-28T23:59:00+01:00"}),
    ("POST", "/auth/login", {"username": "lena", "password": "pw"}),
    ("POST", "/auth/verify", {"request_id": "fixture-request", "code": "123456"}),
    ("GET", "/auth/me", None),
    ("POST", "/auth/logout", None),
    ("POST", "/auth/live-ticket", None),
    ("GET", "/kb?status=pending", None),
    ("POST", "/kb/kne-4ce8284acf81/approve", {"action": "approve", "approver": "Lena Hartmann"}),
    ("GET", "/cards?status=draft", None),
    (
        "POST",
        "/cards/heating_failure_own_boiler/approve",
        {"action": "approve", "approver": "Jonas Albrecht"},
    ),
    ("POST", "/chat/rsv-3eeb36b503f1", {"text": "Any news?"}),
    ("GET", "/voice/token", None),
    ("GET", "/briefs/night?at=22:00", None),
    ("GET", "/metrics/truth", None),
    ("POST", f"/guest-links/{ANNA}", None),
    ("GET", f"/g/{GUEST}", None),
    ("GET", f"/g/{GUEST}/cases/c-3b9f04e1d2a7", None),
    ("POST", "/ops/assistant", {"text": "list urgent cases"}),
    ("POST", "/ops/assistant/end", {"conversation_id": "x"}),
    ("GET", "/ops/memory", None),
    ("POST", "/ops/memory/1/forget", None),
    ("GET", "/ops/metrics", None),
    ("POST", "/webhooks/vonage/inbound", {"message_type": "text", "text": "1"}),
    ("POST", "/webhooks/vonage/status", {"status": "delivered"}),
]


def _routes() -> list[APIRoute]:
    owned = [r for router in ROUTERS for r in router.routes]
    return [r for r in [*owned, *app.router.routes] if isinstance(r, APIRoute)]


def test_every_route_declares_a_response_model():
    binary = {path for _, path in NON_JSON_ROUTES}
    missing = [r.path for r in _routes() if r.response_model is None and r.path not in binary]
    assert missing == []


def test_every_route_is_exercised():
    called = {(m, p.split("?")[0]) for m, p, _ in CALLS}
    called.add(
        ("POST", "/channels/inbound")
    )  # needs an HMAC; see tests/agent/test_guest_channels.py
    called.add(("POST", f"/cases/{S02}/verify"))  # needs a reported fix; see test_fixture_state.py
    for route in _routes():
        for method in route.methods - {m for m, p in NON_JSON_ROUTES if p == route.path}:
            assert any(m == method and _matches(route, p) for m, p in called), (method, route.path)


def _matches(route: APIRoute, path: str) -> bool:
    return route.path_regex.match(path) is not None


@pytest.mark.parametrize(("method", "path", "body"), CALLS, ids=lambda v: str(v)[:40])
def test_stub_returns_its_response_model(client, method, path, body):
    path = path.replace(GUEST, _guest_token())
    response = client.request(method, path, json=body)
    assert response.status_code == 200, response.text
    route = next(r for r in _routes() if method in r.methods and _matches(r, path.split("?")[0]))
    TypeAdapter(route.response_model).validate_python(response.json())


def test_wrong_2fa_code_is_refused(client):
    response = client.post("/auth/verify", json={"request_id": "fixture-request", "code": "000000"})
    assert response.status_code == 401


def test_unknown_case_is_404(client):
    assert client.get("/cases/c-000000000000").status_code == 404


def test_stubs_answer_501_without_fixtures(no_fixtures):
    # Every route is real now; the helper stays for new stubs.
    from fastapi import HTTPException

    from app.routers._stub import require_fixtures

    with pytest.raises(HTTPException) as err:
        require_fixtures("X1")
    assert err.value.status_code == 501


def test_live_socket_starts_with_mode(client):
    with client.websocket_connect(f"/live/{ANNA}?token={_guest_token()}") as ws:
        assert ws.receive_json()["type"] == "mode"


def test_websocket_route_exists():
    sockets = [r for router in ROUTERS for r in router.routes if isinstance(r, APIWebSocketRoute)]
    assert [r.path for r in sockets] == ["/live/{reservation_id}", "/ops/assistant/live"]


def test_openapi_operations_are_typed():
    for path, ops in app.openapi()["paths"].items():
        for method, op in ops.items():
            if (method.upper(), path) in NON_JSON_ROUTES:
                continue
            schema = op["responses"]["200"]["content"]["application/json"]["schema"]
            assert schema, (method, path)


def test_committed_openapi_matches_app():
    assert OUT.read_text() == render(), "run `make openapi` and commit docs/openapi.json"
