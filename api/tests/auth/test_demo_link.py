from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth import session
from app.routers import auth as auth_router

TOKEN = "jury-" + "x" * 40


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(auth_router.router)
    return TestClient(app, follow_redirects=False)


def test_demo_link_logs_the_jury_in_without_2fa(env):
    env(demo_login_token=TOKEN, session_secret="s" * 32)
    r = _client().get("/auth/demo", params={"t": TOKEN})
    assert r.status_code == 303 and r.headers["location"] == "/radar"
    user = session.decode(r.cookies[session.SESSION_COOKIE])
    assert user is not None and user.name == "Jury (demo)"


def test_wrong_token_is_not_found(env):
    env(demo_login_token=TOKEN, session_secret="s" * 32)
    r = _client().get("/auth/demo", params={"t": "guess"})
    assert r.status_code == 404 and session.SESSION_COOKIE not in r.cookies


def test_demo_link_is_off_without_a_token(env):
    env(session_secret="s" * 32)
    r = _client().get("/auth/demo", params={"t": ""})
    assert r.status_code == 404


def test_jury_button_logs_in_while_open(env):
    env(jury_login_open="true", session_secret="s" * 32)
    r = _client().get("/auth/jury")
    assert r.status_code == 303 and r.headers["location"] == "/radar"
    user = session.decode(r.cookies[session.SESSION_COOKIE])
    assert user is not None and user.name == "Jury (demo)"


def test_jury_button_is_off_by_default(env):
    env(session_secret="s" * 32)
    assert _client().get("/auth/jury").status_code == 404
