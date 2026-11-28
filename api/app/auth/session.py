"""HMAC-signed session cookie, live tickets and the `require_staff` dependency for staff routes."""

import base64
import hashlib
import hmac
import json
import time
from typing import Annotated, Literal

from fastapi import Cookie, Depends, HTTPException, Response, status
from pydantic import ValidationError

from app.auth.staff import staff_settings
from app.contracts import ApprovalRequest, SessionUser
from app.settings import get_settings

SESSION_COOKIE = "ticketanic_session"
TICKET_TTL_S = 60

Audience = Literal["session", "live"]


def _sign(payload: bytes) -> str:
    key = get_settings().session_secret.get_secret_value().encode()
    return hmac.new(key, payload, hashlib.sha256).hexdigest()


def _ttl(aud: Audience) -> int:
    return TICKET_TTL_S if aud == "live" else staff_settings().session_ttl_minutes * 60


def encode(user: SessionUser, now: float | None = None, aud: Audience = "session") -> str:
    exp = int((now or time.time()) + _ttl(aud))
    raw = json.dumps({**user.model_dump(), "exp": exp, "aud": aud}).encode()
    # No '=' padding: it would force cookie quoting.
    payload = base64.urlsafe_b64encode(raw).rstrip(b"=")
    return f"{payload.decode()}.{_sign(payload)}"


def decode(token: str, now: float | None = None, aud: Audience = "session") -> SessionUser | None:
    payload, _, signature = token.rpartition(".")
    if not payload or not hmac.compare_digest(signature.encode(), _sign(payload.encode()).encode()):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if data.pop("aud") != aud or data.pop("exp") < (now or time.time()):
            return None
        return SessionUser.model_validate(data)
    except (ValueError, KeyError, TypeError, AttributeError, ValidationError):
        return None


def live_ticket(user: SessionUser) -> str:
    return encode(user, aud="live")


def set_cookie(response: Response, user: SessionUser) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        encode(user),
        max_age=_ttl("session"),
        httponly=True,
        samesite="lax",
        secure=get_settings().secure_cookies,
    )


def clear_cookie(response: Response) -> None:
    response.delete_cookie(
        SESSION_COOKIE, httponly=True, samesite="lax", secure=get_settings().secure_cookies
    )


def require_staff(
    ticketanic_session: Annotated[str | None, Cookie()] = None,
) -> SessionUser:
    user = decode(ticketanic_session) if ticketanic_session else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "login required")
    return user


Staff = Annotated[SessionUser, Depends(require_staff)]
STAFF_ONLY = [Depends(require_staff)]


def signed_by_session(body: ApprovalRequest, user: SessionUser) -> ApprovalRequest:
    """The approver is the logged-in user; the body's `approver` field is ignored."""
    return body.model_copy(update={"approver": user.name})
