from types import SimpleNamespace
from typing import Annotated

import bcrypt
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from vonage_http_client.errors import HttpRequestError

from app.auth import session, verify
from app.auth.ratelimit import RateLimit
from app.auth.staff import NotConfiguredError, check_password
from app.contracts import SessionUser
from app.routers import auth as auth_router

HASH = bcrypt.hashpw(b"correct horse", bcrypt.gensalt(rounds=4)).decode()


@pytest.fixture(autouse=True)
def reset_limits():
    auth_router.login_limit.reset()
    auth_router.verify_limit.reset()


@pytest.fixture
def live_password(env):
    env(staff_password_hash=HASH, staff_username="lena")


class FakeVerify:
    def __init__(self, ok: bool = True):
        self.ok = ok
        self.started = []

    def start_verification(self, request):
        self.started.append(request)
        return SimpleNamespace(request_id="req-1")

    def check_code(self, request_id, code):
        if not self.ok:
            raise HttpRequestError.__new__(HttpRequestError)
        return SimpleNamespace(status="completed")


@pytest.fixture
def fake_verify(vonage_keys, monkeypatch):
    vonage_keys(staff_phone="+49 151 0000")
    fake = FakeVerify()
    monkeypatch.setattr(verify.vonage, "client", lambda api_host=None: SimpleNamespace(verify=fake))
    return fake


def test_password_hash_checked(live_password):
    assert check_password("lena", "correct horse")
    assert not check_password("lena", "wrong")
    assert not check_password("mallory", "correct horse")


def test_no_hash_outside_fixtures_is_not_configured(env):
    env(use_fixtures="false")
    with pytest.raises(NotConfiguredError):
        check_password("lena", "x")


def test_verify_mock_accepts_fixture_code(env):
    request_id = verify.start()
    assert request_id.startswith("mock-")
    assert verify.check(request_id, verify.MOCK_CODE)
    assert not verify.check(request_id, "000000")


def test_verify_real_starts_sms_to_staff_phone(fake_verify):
    assert verify.start() == "req-1"
    request = fake_verify.started[0]
    assert request.brand == "Ticketanic"
    assert request.workflow[0].to == "491510000"


def test_verify_real_check(fake_verify):
    assert verify.check("req-1", "1234")
    fake_verify.ok = False
    assert not verify.check("req-1", "1234")


def test_verify_real_needs_phone(vonage_keys, monkeypatch):
    vonage_keys()
    with pytest.raises(NotConfiguredError):
        verify.start()


def test_session_round_trip():
    user = SessionUser(name="Lena Hartmann", role="staff")
    assert session.decode(session.encode(user)) == user


def test_session_rejects_tampered_and_expired():
    token = session.encode(SessionUser(name="Lena", role="staff"), now=1000)
    payload, _, sig = token.rpartition(".")
    assert session.decode(f"{payload}x.{sig}", now=1000) is None
    assert session.decode(token, now=10**10) is None
    assert session.decode("garbage", now=1000) is None


def test_login_and_verify_flow_sets_cookie(client, live_password):
    login = client.post("/auth/login", json={"username": "lena", "password": "correct horse"})
    assert login.status_code == 200
    request_id = login.json()["request_id"]
    verified = client.post("/auth/verify", json={"request_id": request_id, "code": "123456"})
    assert verified.status_code == 200
    cookie = verified.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert session.decode(client.cookies[session.SESSION_COOKIE]).name == "Lena Hartmann"


def test_login_wrong_password(client, live_password):
    response = client.post("/auth/login", json={"username": "lena", "password": "nope"})
    assert response.status_code == 401


def test_login_without_hash_outside_fixtures_is_503(client, env):
    env(use_fixtures="false")
    response = client.post("/auth/login", json={"username": "lena", "password": "x"})
    assert response.status_code == 503


def test_verify_refuses_default_secret_outside_fixtures(client, env):
    env(use_fixtures="false", session_secret="dev-only-change-me")
    response = client.post("/auth/verify", json={"request_id": "r", "code": "123456"})
    assert response.status_code == 503


def test_verify_wrong_code(client, env):
    response = client.post("/auth/verify", json={"request_id": "r", "code": "654321"})
    assert response.status_code == 401


def test_login_is_rate_limited(client, live_password):
    codes = [
        client.post("/auth/login", json={"username": "lena", "password": "nope"}).status_code
        for _ in range(auth_router.login_limit.max_calls + 1)
    ]
    assert codes[-1] == 429 and 429 not in codes[:-1]


def test_require_staff_dependency():
    app = FastAPI()

    @app.get("/private")
    def private(user: Annotated[SessionUser, Depends(session.require_staff)]):
        return user.model_dump()

    c = TestClient(app)
    assert c.get("/private").status_code == 401
    c.cookies.set(session.SESSION_COOKIE, "forged.sig")
    assert c.get("/private").status_code == 401
    c.cookies.set(session.SESSION_COOKIE, session.encode(SessionUser(name="Lena", role="lead")))
    assert c.get("/private").json() == {"name": "Lena", "role": "lead"}


def test_rate_limit_window_slides(monkeypatch):
    clock = iter([0.0, 0.5, 1.0, 2.5])
    monkeypatch.setattr("app.auth.ratelimit.time.monotonic", lambda: next(clock))
    limit = RateLimit(max_calls=2, per_seconds=2)
    request = SimpleNamespace(client=SimpleNamespace(host="1.2.3.4"))
    limit(request)
    limit(request)
    with pytest.raises(Exception, match="429"):
        limit(request)
    limit(request)


def test_non_ascii_inputs_do_not_crash(client, env):
    assert session.decode("eyJ9.ä") is None
    response = client.post("/auth/login", json={"username": "lenä", "password": "x"})
    assert response.status_code == 401


def test_overlong_password_is_refused_not_500(client, live_password):
    response = client.post("/auth/login", json={"username": "lena", "password": "x" * 100})
    assert response.status_code == 401
