"""Environment settings (pydantic-settings) and the data-pack snapshot time."""

from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

API_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = API_DIR.parent
SNAPSHOT_AT = datetime(2026, 11, 28, 10, 0, tzinfo=ZoneInfo("Europe/Berlin"))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_DIR / ".env", API_DIR / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    use_fixtures: bool = True
    fallback: bool = False
    live_clock: bool | None = None  # None: on in real mode, off with fixtures
    data_dir: Path = REPO_DIR / "data" / "arbio" / "data"
    playbooks_dir: Path = API_DIR / "playbooks"
    web_origin: str = "http://localhost:3000"  # comma-separated; the first one decides Secure
    session_secret: SecretStr = SecretStr("dev-only-change-me")

    clickhouse_host: str = "localhost"
    clickhouse_port: int = 8443
    clickhouse_user: str = "default"
    clickhouse_password: SecretStr = SecretStr("")
    clickhouse_database: str = "ticketanic"
    clickhouse_secure: bool = True

    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-4-neon"
    gradium_api_key: SecretStr = SecretStr("")
    vonage_api_key: str = ""
    vonage_api_secret: SecretStr = SecretStr("")
    vonage_application_id: str = ""
    vonage_private_key_path: Path | None = None
    vonage_whatsapp_sandbox_number: str = ""
    vonage_mock: bool = True
    tavily_api_key: SecretStr = SecretStr("")
    slack_webhook_url: SecretStr = SecretStr("")
    outbound_webhook_url: SecretStr = SecretStr("")
    outbound_webhook_secret: SecretStr = SecretStr("")

    @property
    def live_clock_enabled(self) -> bool:
        return (not self.use_fixtures) if self.live_clock is None else self.live_clock

    @property
    def web_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.web_origin.split(",") if o.strip()]

    @property
    def secure_cookies(self) -> bool:
        return self.web_origins[0].startswith("https://")


@lru_cache
def get_settings() -> Settings:
    return Settings()
