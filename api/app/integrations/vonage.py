"""Vonage Messages (WhatsApp) sender, inbound parsing and webhook signature check (A4)."""

import hashlib
import hmac
import itertools
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from typing import Any, Literal

import httpx
import jwt
from pydantic import BaseModel, ConfigDict, SecretStr
from pydantic_settings import BaseSettings
from vonage import Auth, HttpClientOptions, Vonage
from vonage_messages import WhatsappText

from app.contracts import Event
from app.contracts.common import BERLIN
from app.integrations import stt
from app.settings import Settings, get_settings

log = logging.getLogger(__name__)

TIMEOUT_S = 10
SOURCE_FILE = "vonage_whatsapp"
ACCEPT_WORDS = {"1", "ja", "yes", "ok", "okay"}
CANNOT_WORDS = {"2", "nein", "no"}


class VonageExtraSettings(BaseSettings):
    model_config = Settings.model_config

    vonage_signature_secret: SecretStr = SecretStr("")
    vonage_webhook_token: SecretStr = SecretStr("")
    vonage_messages_host: str = "messages-sandbox.nexmo.com"


@lru_cache
def extra_settings() -> VonageExtraSettings:
    return VonageExtraSettings()


def credentials_present() -> bool:
    s = get_settings()
    path = s.vonage_private_key_path
    return bool(s.vonage_application_id and path and path.is_file())


def messages_mocked() -> bool:
    return get_settings().vonage_mock or not credentials_present()


def client(api_host: str | None = None) -> Vonage:
    s = get_settings()
    if s.vonage_private_key_path is None:
        raise RuntimeError("VONAGE_PRIVATE_KEY_PATH is not set")
    auth = Auth(
        application_id=s.vonage_application_id,
        private_key=s.vonage_private_key_path.read_text(),
    )
    options = HttpClientOptions(timeout=TIMEOUT_S, **({"api_host": api_host} if api_host else {}))
    return Vonage(auth, options)


def normalise_number(number: str) -> str:
    """Vonage wants E.164 without '+' or '00'."""
    digits = "".join(ch for ch in number if ch.isdigit())
    return digits.removeprefix("00")


def mask_number(number: str) -> str:
    return f"***{number[-4:]}" if len(number) > 4 else "***"


@dataclass(frozen=True)
class SentMessage:
    message_uuid: str
    to: str
    text: str
    mocked: bool
    case_id: str | None = None
    step_id: str | None = None
    language: str | None = None


SENT: list[SentMessage] = []
# Last task sent to each number, so a bare "1" reply can be tied to its case and step.
LAST_TASK: dict[str, SentMessage] = {}
DELIVERY: dict[str, str] = {}


def send_whatsapp(
    to: str,
    text: str,
    *,
    case_id: str | None = None,
    step_id: str | None = None,
    language: str | None = None,
    force_mock: bool = False,
) -> SentMessage:
    number = normalise_number(to)
    if force_mock or messages_mocked():
        message_uuid = f"mock-{uuid.uuid4()}"
        mocked = True
    else:
        message = WhatsappText(
            to=number,
            from_=normalise_number(get_settings().vonage_whatsapp_sandbox_number),
            text=text,
        )
        response = client(extra_settings().vonage_messages_host).messages.send(message)
        message_uuid = response.message_uuid
        mocked = False
    sent = SentMessage(message_uuid, number, text, mocked, case_id, step_id, language)
    SENT.append(sent)
    LAST_TASK[number] = sent
    # Text may hold door or keybox codes, so only its length is logged.
    log.info(
        "whatsapp %s to %s uuid=%s chars=%d",
        "mocked" if mocked else "sent",
        mask_number(number),
        message_uuid,
        len(text),
    )
    return sent


class SignatureError(Exception):
    pass


def check_signature(authorization: str | None, raw_body: bytes) -> None:
    """Raise SignatureError unless the request carries a valid Vonage signed JWT.

    Without a signature secret, unsigned webhooks pass only in mock mode.
    """
    secret = extra_settings().vonage_signature_secret.get_secret_value()
    if not secret:
        if messages_mocked():
            return
        raise SignatureError("VONAGE_SIGNATURE_SECRET is not set")
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise SignatureError("missing bearer token")
    try:
        claims = jwt.decode(
            token, secret, algorithms=["HS256"], options={"require": ["payload_hash"]}
        )
    except jwt.InvalidTokenError as err:
        raise SignatureError("bad or malformed token") from err
    if not hmac.compare_digest(str(claims["payload_hash"]), hashlib.sha256(raw_body).hexdigest()):
        raise SignatureError("payload hash mismatch")


def check_webhook(authorization: str | None, raw_body: bytes, url_token: str | None) -> None:
    """A signed JWT, or the shared URL token when no Authorization header is sent."""
    # The Messages sandbox posts WhatsApp webhooks unsigned, so it gets a long secret in the URL.
    expected = extra_settings().vonage_webhook_token.get_secret_value()
    if not authorization and expected and url_token:
        if hmac.compare_digest(url_token.encode(), expected.encode()):
            return
        raise SignatureError("bad URL token")
    check_signature(authorization, raw_body)


class InboundMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    message_uuid: str = ""
    message_type: str = "unknown"
    channel: str = "whatsapp"
    to: str = ""
    from_: str = ""
    timestamp: datetime | None = None
    text: str | None = None
    audio_url: str | None = None

    @classmethod
    def parse(cls, body: dict[str, Any]) -> "InboundMessage":
        audio = body.get("audio") or {}
        return cls.model_validate(
            {**body, "from_": body.get("from", ""), "audio_url": audio.get("url")}
        )


Reply = Literal["accept", "cannot", "other"]


def classify_reply(text: str) -> Reply:
    word = text.strip().lower().rstrip(".!")
    if word in ACCEPT_WORDS:
        return "accept"
    if word in CANNOT_WORDS:
        return "cannot"
    return "other"


_seq = itertools.count(1)
# Local seq only; the engine assigns the global seq when it stores the event.
EVENTS: list[Event] = []


def _event(kind: Literal["field_reply", "field_voice"], msg: InboundMessage, **data: Any) -> Event:
    task = LAST_TASK.get(normalise_number(msg.from_))
    event = Event(
        ts=msg.timestamp.astimezone(BERLIN) if msg.timestamp else datetime.now(BERLIN),
        seq=next(_seq),
        kind=kind,
        entity_ids=[],
        payload={
            "from": normalise_number(msg.from_),
            "message_uuid": msg.message_uuid,
            "case_id": task.case_id if task else None,
            "step_id": task.step_id if task else None,
            "in_reply_to": task.message_uuid if task else None,
            **data,
        },
        source_file=SOURCE_FILE,
        source_id=msg.message_uuid,
        actor=normalise_number(msg.from_),
    )
    EVENTS.append(event)
    return event


def text_reply_event(msg: InboundMessage) -> Event:
    return _event("field_reply", msg, reply=classify_reply(msg.text or ""), text=msg.text or "")


async def download_audio(url: str) -> bytes:
    if not url.startswith("https://"):
        raise ValueError("audio url must be https")
    headers = {}
    if credentials_present():
        token = client().http_client.auth.generate_application_jwt()
        headers["Authorization"] = f"Bearer {token.decode()}"
    async with httpx.AsyncClient(timeout=TIMEOUT_S, follow_redirects=True) as http:
        response = await http.get(url, headers=headers)
        response.raise_for_status()
        return response.content


async def voice_note_event(msg: InboundMessage) -> Event:
    # Mock mode accepts unsigned webhooks, so never fetch a caller-supplied URL there.
    audio = b"" if messages_mocked() or not msg.audio_url else await download_audio(msg.audio_url)
    task = LAST_TASK.get(normalise_number(msg.from_))
    language = task.language if task else None
    transcript = await stt.transcribe(audio, language)
    return _event("field_voice", msg, transcript=transcript, language=language)


def record_status(body: dict[str, Any]) -> None:
    message_uuid = str(body.get("message_uuid", ""))
    status = str(body.get("status", "unknown"))
    if message_uuid:
        DELIVERY[message_uuid] = status
    log.info("whatsapp status uuid=%s status=%s", message_uuid or "-", status)
