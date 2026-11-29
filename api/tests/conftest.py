import os
from collections.abc import Iterator

import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from pydantic_settings import BaseSettings

from app.agent import guest_channels
from app.agent.context import get_context_provider
from app.agent.learn import get_card_store, get_kb_store
from app.auth import session
from app.auth.staff import staff_settings, staff_user
from app.db.client import get_client
from app.engine.actions import engine_settings
from app.engine.fixture_state import get_fixture_state
from app.extract.gemini import get_gemini
from app.integrations.vonage import extra_settings
from app.main import app
from app.routers import auth as auth_router
from app.routers import chat as chat_router
from app.routers import guest as guest_router
from app.routers import live as live_router
from app.settings import API_DIR, REPO_DIR, get_settings

ENV_FILES = (REPO_DIR / ".env", API_DIR / ".env")
SERVICE_PREFIXES = (
    "GEMINI_",
    "GRADIUM_",
    "VONAGE_",
    "TAVILY_",
    "CLICKHOUSE_",
    "STAFF_",
    "SESSION_",
    "DISPATCH_",
    "SLACK_",
    "OUTBOUND_",
    "CHANNEL_",
)
APP_KEYS = ("USE_FIXTURES", "FALLBACK", "DATA_DIR", "WEB_ORIGIN", "VERIFY_BRAND")
CACHES = (
    get_settings,
    staff_settings,
    engine_settings,
    extra_settings,
    get_gemini,
    get_client,
    get_kb_store,
    get_card_store,
    get_fixture_state,
    get_context_provider,
    guest_channels.channel_settings,
)
LIMITS = (
    auth_router.login_limit,
    auth_router.verify_limit,
    auth_router.login_user_limit,
    auth_router.verify_request_limit,
    guest_router.read_limit,
    guest_router.report_limit,
    chat_router.token_limit,
    chat_router.ip_limit,
    live_router.guest_call_limit,
    live_router.ip_call_limit,
)


def _clear_caches() -> None:
    guest_channels.reset()
    for cache in CACHES:
        cache.cache_clear()
    for limit in LIMITS:
        limit.reset()


def _app_settings_classes() -> list[type[BaseSettings]]:
    found, stack = [], list(BaseSettings.__subclasses__())
    while stack:
        cls = stack.pop()
        stack.extend(cls.__subclasses__())
        if cls.__module__.startswith("app."):
            found.append(cls)
    return found


def _is_service_key(key: str) -> bool:
    return key.startswith(SERVICE_PREFIXES) or key in APP_KEYS


def _hermetic(monkeypatch: pytest.MonkeyPatch) -> None:
    for cls in _app_settings_classes():
        monkeypatch.setitem(cls.model_config, "env_file", None)
    for key in [k for k in os.environ if _is_service_key(k)]:
        monkeypatch.delenv(key)


def _load_env_files(monkeypatch: pytest.MonkeyPatch) -> None:
    # Live fixtures check os.environ, so .env values are exported; real env vars win.
    for path in ENV_FILES:
        for key, value in dotenv_values(path).items():
            if value and key not in os.environ:
                monkeypatch.setenv(key, value)


@pytest.fixture(autouse=True)
def isolated_env(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    if request.node.get_closest_marker("live"):
        _load_env_files(monkeypatch)
    else:
        _hermetic(monkeypatch)
    _clear_caches()
    yield
    _clear_caches()


@pytest.fixture
def anon() -> TestClient:
    return TestClient(app)


@pytest.fixture
def client(anon: TestClient) -> TestClient:
    """Logged-in staff client; use `anon` for unauthenticated calls."""
    anon.cookies.set(session.SESSION_COOKIE, session.encode(staff_user()))
    return anon


@pytest.fixture
def no_fixtures(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("USE_FIXTURES", "false")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
