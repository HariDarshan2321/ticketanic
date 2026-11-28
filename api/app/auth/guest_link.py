"""Signed guest links: reservation id + expiry, HMAC-SHA256 keyed from SESSION_SECRET."""

import base64
import hashlib
import hmac
import time
from dataclasses import dataclass

from app.settings import get_settings

DEFAULT_TTL_S = 14 * 24 * 3600
_KEY_LABEL = b"ticketanic/guest-link/v1"
_SEP = "|"


@dataclass(frozen=True)
class GuestClaim:
    reservation_id: str
    expires_at: int


def _key() -> bytes:
    secret = get_settings().session_secret.get_secret_value().encode()
    return hmac.new(secret, _KEY_LABEL, hashlib.sha256).digest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign(reservation_id: str, expires_at: int) -> str:
    if _SEP in reservation_id:
        raise ValueError("reservation id must not contain the separator")
    payload = f"{reservation_id}{_SEP}{expires_at}".encode()
    return f"{_b64(payload)}.{_b64(hmac.new(_key(), payload, hashlib.sha256).digest())}"


def mint(reservation_id: str, ttl_s: int = DEFAULT_TTL_S, now: float | None = None) -> GuestClaim:
    return GuestClaim(reservation_id, int((now or time.time()) + ttl_s))


def verify(token: str, now: float | None = None) -> GuestClaim | None:
    payload_b64, _, sig_b64 = token.partition(".")
    try:
        payload, sig = _unb64(payload_b64), _unb64(sig_b64)
    except ValueError:
        return None
    if not hmac.compare_digest(sig, hmac.new(_key(), payload, hashlib.sha256).digest()):
        return None
    try:
        rsv, _, exp = payload.decode().rpartition(_SEP)
        expires_at = int(exp)
    except (UnicodeDecodeError, ValueError):
        return None
    if not rsv or expires_at < (now or time.time()):
        return None
    return GuestClaim(rsv, expires_at)


def grants(token: str | None, reservation_id: str) -> bool:
    claim = verify(token) if token else None
    return claim is not None and claim.reservation_id == reservation_id
