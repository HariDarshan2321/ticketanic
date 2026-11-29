from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.settings import get_settings


class _InlineThread:
    def __init__(self, target, **_):
        self.target = target

    def start(self):
        self.target()


def _start_app(monkeypatch, use_fixtures: str):
    monkeypatch.setenv("USE_FIXTURES", use_fixtures)
    get_settings.cache_clear()
    with (
        patch("app.main._warm_engine") as warm,
        patch("app.main.threading.Thread", _InlineThread),
        TestClient(app),
    ):
        pass
    get_settings.cache_clear()
    return warm


def test_real_mode_warms_the_engine_at_startup(monkeypatch):
    _start_app(monkeypatch, "false").assert_called_once()


def test_fixture_mode_does_not_start_the_engine(monkeypatch):
    _start_app(monkeypatch, "true").assert_not_called()
