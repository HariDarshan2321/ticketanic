import os

from app.auth.staff import StaffSettings
from app.extract.gemini import GeminiSettings
from app.integrations.gradium import GradiumConfig
from app.integrations.vonage import VonageExtraSettings
from app.settings import Settings, get_settings
from tests.conftest import _app_settings_classes, _is_service_key


def test_every_settings_class_ignores_env_files():
    classes = set(_app_settings_classes())
    assert {Settings, StaffSettings, GeminiSettings, GradiumConfig, VonageExtraSettings} <= classes
    assert all(cls.model_config.get("env_file") is None for cls in classes)


def test_service_env_vars_are_stripped():
    assert not [key for key in os.environ if _is_service_key(key)]
    s = get_settings()
    assert not s.gemini_api_key.get_secret_value()
    assert s.vonage_mock is True
