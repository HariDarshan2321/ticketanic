from collections.abc import Callable, Iterator

import pytest

from app.auth.staff import staff_settings
from app.integrations.vonage import extra_settings
from app.settings import get_settings

CACHES = (get_settings, extra_settings, staff_settings)
VONAGE_KEYS = ("VONAGE_APPLICATION_ID", "VONAGE_PRIVATE_KEY_PATH", "VONAGE_SIGNATURE_SECRET")


def _clear() -> None:
    for cache in CACHES:
        cache.cache_clear()


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., None]]:
    for key in (*VONAGE_KEYS, "STAFF_PASSWORD_HASH", "TAVILY_API_KEY"):
        monkeypatch.setenv(key, "")
    monkeypatch.setenv("VONAGE_MOCK", "true")
    monkeypatch.setenv("FALLBACK", "false")

    def set_env(**values: str) -> None:
        for key, value in values.items():
            monkeypatch.setenv(key.upper(), value)
        _clear()

    _clear()
    yield set_env
    _clear()


@pytest.fixture
def vonage_keys(env, tmp_path) -> Callable[..., None]:
    key = tmp_path / "private.key"
    key.write_text("not-a-real-key")

    def set_keys(**extra: str) -> None:
        env(vonage_application_id="app-id", vonage_private_key_path=str(key), **extra)

    return set_keys
