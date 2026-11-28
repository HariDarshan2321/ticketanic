"""HMAC-signed session cookie and the `require_staff` dependency for staff routes."""

import base64
import hashlib
import hmac
import json
import time
from typing import Annotated

from fastapi import Cookie, HTTPException, Response, status
from pydantic import ValidationError

from app.auth.staff import staff_settings
from app.contracts import SessionUser
from app.settings import get_settings

SESSION_COOKIE = "ticketanic_session"


def _sign(payload: bytes) -> str:
    key = get_settings().session_secret.get_secret_value().encode()
    return hmac.new(key, payload, hashlib.sha256).hexdigest()


def encode(user: SessionUser, now: float | None = None) -> str:
    exp = int((now or time.time()) + staff_settings().session_ttl_minutes * 60)
    raw = json.dumps({**user.model_dump(), "exp": exp}).encode()
    # No '=' padding: it would force cookie quoting.
    payload = base64.urlsafe_b64encode(raw).rstrip(b"=")
    return f"{payload.decode()}.{_sign(payload)}"


def decode(token: str, now: float | None = None) -> SessionUser | None:
    payload, _, signature = token.rpartition(".")
    if not payload or not hmac.compare_digest(signature.encode(), _sign(payload.encode()).encode()):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if data.pop("exp") < (now or time.time()):
            return None
        return SessionUser.model_validate(data)
    except (ValueError, KeyError, TypeError, ValidationError):
        return None


def set_cookie(response: Response, user: SessionUser) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        encode(user),
        max_age=staff_settings().session_ttl_minutes * 60,
        httponly=True,
        samesite="lax",
        secure=get_settings().web_origin.startswith("https://"),
    )


def require_staff(
    ticketanic_session: Annotated[str | None, Cookie()] = None,
) -> SessionUser:
    user = decode(ticketanic_session) if ticketanic_session else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "login required")
    return user
