"""The single demo staff user: bcrypt password hash and phone from env."""

import hmac
from functools import lru_cache
from typing import Literal

import bcrypt
from pydantic import SecretStr
from pydantic_settings import BaseSettings

from app.contracts import SessionUser
from app.integrations import vonage
from app.settings import Settings, get_settings

BCRYPT_MAX_BYTES = 72


class StaffSettings(BaseSettings):
    model_config = Settings.model_config

    staff_username: str = "lena"
    staff_name: str = "Lena Hartmann"
    staff_role: Literal["staff", "lead", "admin"] = "staff"
    staff_password_hash: SecretStr = SecretStr("")
    staff_phone: str = ""
    verify_brand: str = "Ticketanic"
    session_ttl_minutes: int = 480
    # One-click jury login without 2FA; off while empty. Share only in the submission form.
    demo_login_token: SecretStr = SecretStr("")
    # Public "Jury login" button on the login page; anyone can use it while true.
    jury_login_open: bool = False


@lru_cache
def staff_settings() -> StaffSettings:
    return StaffSettings()


class NotConfiguredError(Exception):
    pass


def staff_user() -> SessionUser:
    s = staff_settings()
    return SessionUser(name=s.staff_name, role=s.staff_role)


def check_password(username: str, password: str) -> bool:
    s = staff_settings()
    stored = s.staff_password_hash.get_secret_value().encode()
    if not stored:
        # No hash means no password check, so allow it only when 2FA is the fixture mock too.
        if get_settings().use_fixtures and not vonage.credentials_present():
            return hmac.compare_digest(username.encode(), s.staff_username.encode())
        raise NotConfiguredError("STAFF_PASSWORD_HASH is not set")
    user_ok = hmac.compare_digest(username.encode(), s.staff_username.encode())
    secret = password.encode()
    # bcrypt 5 raises on inputs over 72 bytes instead of truncating.
    password_ok = len(secret) <= BCRYPT_MAX_BYTES and bcrypt.checkpw(secret, stored)
    return user_ok and password_ok
