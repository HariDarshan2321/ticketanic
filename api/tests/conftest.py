import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.settings import get_settings


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def no_fixtures(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("USE_FIXTURES", "false")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
