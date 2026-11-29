"""Outbound case notifications to Slack and a signed generic webhook; off unless configured."""

import hashlib
import hmac
import json
import logging
from typing import Any, Literal

import httpx
from pydantic import BaseModel

from app.contracts import Case
from app.engine.mask import mask_text
from app.settings import get_settings

log = logging.getLogger(__name__)

TIMEOUT_S = 3.0
SIGNATURE_HEADER = "X-Ticketanic-Signature"
NotifyKind = Literal["opened", "escalated", "closed"]
_HEADINGS = {"opened": "New case", "escalated": "Escalated", "closed": "Closed"}


class NotifyEvent(BaseModel):
    kind: NotifyKind
    case_id: str
    title: str
    priority: str
    owner: str
    next_step: str | None = None
    url: str
    reason: str | None = None


def build_event(case: Case, kind: NotifyKind, reason: str | None = None) -> NotifyEvent:
    return NotifyEvent(
        kind=kind,
        case_id=case.case_id,
        title=mask_text(case.title),
        priority=case.priority,
        owner=case.owner.person or case.owner.team,
        next_step=mask_text(case.next_step) if case.next_step else None,
        url=f"{get_settings().web_origins[0]}/cases/{case.case_id}",
        reason=mask_text(reason) if reason else None,
    )


def slack_payload(event: NotifyEvent) -> dict[str, Any]:
    head = f"{_HEADINGS[event.kind]}: {event.title}"
    fields = [
        {"type": "mrkdwn", "text": f"*Priority*\n{event.priority}"},
        {"type": "mrkdwn", "text": f"*Owner*\n{event.owner}"},
        {"type": "mrkdwn", "text": f"*Next step*\n{event.next_step or '-'}"},
    ]
    if event.reason:
        fields.append({"type": "mrkdwn", "text": f"*Reason*\n{event.reason}"})
    button = {"type": "button", "text": {"type": "plain_text", "text": "Open case"}}
    return {
        "text": head,
        "blocks": [
            {"type": "header", "text": {"type": "plain_text", "text": head[:150]}},
            {"type": "section", "fields": fields},
            {"type": "actions", "elements": [{**button, "url": event.url}]},
        ],
    }


def sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _post(
    client: httpx.Client, channel: str, url: str, body: bytes, headers: dict[str, str]
) -> None:
    if not url.startswith("https://"):
        log.warning("notify %s skipped: URL is not https", channel)
        return
    try:
        client.post(
            url, content=body, headers={"Content-Type": "application/json", **headers}
        ).raise_for_status()
    except httpx.HTTPError as exc:
        # The URL can be a secret and the body holds case text, so log neither.
        log.warning("notify %s failed: %s", channel, type(exc).__name__)


def notify(event: NotifyEvent, *, transport: httpx.BaseTransport | None = None) -> None:
    s = get_settings()
    slack = s.slack_webhook_url.get_secret_value()
    hook = s.outbound_webhook_url.get_secret_value()
    if not (slack or hook):
        return
    with httpx.Client(timeout=TIMEOUT_S, transport=transport) as client:
        if slack:
            _post(client, "slack", slack, json.dumps(slack_payload(event)).encode(), {})
        if hook:
            body = json.dumps(event.model_dump(mode="json")).encode()
            secret = s.outbound_webhook_secret.get_secret_value()
            signed = {SIGNATURE_HEADER: sign(secret, body)} if secret else {}
            _post(client, "webhook", hook, body, signed)
