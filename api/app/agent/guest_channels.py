"""Guests writing outside our signed link (Airbnb, Booking, email relays; stray WhatsApp)."""

import hashlib
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from typing import Any

from pydantic import SecretStr
from pydantic_settings import BaseSettings

from app import fixtures
from app.agent.context import ContextProvider, mask_secrets
from app.agent.guest import AgentSentence, GuestAgent, TurnResult, classify_owner
from app.agent.policy import CLOSING_LINE
from app.contracts.common import BERLIN
from app.engine.cases import case_id_for, due_at
from app.settings import Settings

log = logging.getLogger(__name__)

MAX_SENTENCES = 3
UNKNOWN_RULE = "UNKNOWN"
ASK_LINE = (
    "Thank you for your message. Please send your booking reference so we can find your stay. "
    "A colleague will look at your message."
)
LABELS = {
    "whatsapp": "WhatsApp",
    "airbnb": "Airbnb",
    "booking": "Booking.com",
    "bookingcom": "Booking.com",
    "email": "Email",
}


class ChannelSettings(BaseSettings):
    model_config = Settings.model_config

    channel_webhook_secret: SecretStr = SecretStr("")


@lru_cache
def channel_settings() -> ChannelSettings:
    return ChannelSettings()


# In-memory like vonage.LAST_TASK; the API runs as a single instance.
AGENTS: dict[tuple[str, str], GuestAgent] = {}
THREADS: dict[tuple[str, str], str] = {}
UNKNOWN_CASES: dict[tuple[str, str], str] = {}


def reset() -> None:
    for state in (AGENTS, THREADS, UNKNOWN_CASES):
        state.clear()


def label(channel: str) -> str:
    return LABELS.get(channel, channel.replace("_", " ").title())


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _same_platform(channel: str, channel_name: str) -> bool:
    a, b = _slug(channel), _slug(channel_name)
    return not b or a.startswith(b) or b.startswith(a)


def find_reservation(
    channel: str,
    platform_reservation_id: str | None,
    sources: dict[str, dict[str, dict[str, Any]]] | None = None,
) -> str | None:
    """Our reservation id for an id or a platform booking reference."""
    if not platform_reservation_id:
        return None
    reservations = (sources or fixtures.sources()).get("reservations.json", {})
    if platform_reservation_id in reservations:
        return platform_reservation_id
    for rsv_id, rsv in reservations.items():
        refs = {str(rsv.get("channelReservationId") or ""), str(rsv.get("externalId") or "")}
        if platform_reservation_id in refs and _same_platform(
            channel, str(rsv.get("channelName") or "")
        ):
            return rsv_id
    return None


def _chat_reply(sentences: list[str]) -> str:
    closings = set(CLOSING_LINE.values())
    return " ".join([s for s in sentences if s not in closings][:MAX_SENTENCES])


@dataclass(frozen=True)
class GuestAnswer:
    reply: str
    handover: bool
    case_id: str | None


async def _talk(
    provider: ContextProvider, case_id: str | None, who: str, channel: str, text: str
) -> None:
    if case_id and text:
        talk = {"channel": channel, "label": label(channel), "from": who, "text": text}
        await provider.add_case_event(
            case_id, "evidence_added", {"evidence": [], "guest_talk": talk}, "guest_agent"
        )


async def answer_guest(
    provider: ContextProvider, reservation_id: str, channel: str, thread: str, text: str
) -> GuestAnswer:
    key = (channel, thread)
    agent = AGENTS.get(key)
    if agent is None:
        agent = AGENTS[key] = GuestAgent(reservation_id, provider, channel=channel)
    spoken: list[str] = []
    result: TurnResult | None = None
    async for out in agent.turn(text):
        if isinstance(out, AgentSentence):
            spoken.append(out.text)
        else:
            result = out
    ctx = await provider.load(reservation_id)
    reply = mask_secrets(_chat_reply(spoken), ctx.secrets)
    case_id = result.case_id if result else None
    await _talk(provider, case_id, "guest", channel, mask_secrets(text, ctx.secrets))
    await _talk(provider, case_id, "agent", channel, reply)
    return GuestAnswer(reply, bool(result and result.handover), case_id)


async def open_unknown_case(
    provider: ContextProvider, channel: str, sender: str, text: str, guest_name: str | None = None
) -> str:
    """One handover case per unmatched sender or thread; later messages are added as evidence."""
    key = (channel, sender)
    tag = hashlib.sha256(f"{channel}|{sender}".encode()).hexdigest()[:8]
    case_id = UNKNOWN_CASES.get(key) or case_id_for(UNKNOWN_RULE, [f"unknown-{tag}"])
    if key not in UNKNOWN_CASES:
        team, priority = classify_owner("")
        who = f" ({guest_name})" if guest_name else ""
        await provider.add_case_event(
            case_id,
            "opened",
            {
                "rule": UNKNOWN_RULE,
                "title": f"Unknown sender via {label(channel)}{who}",
                "lane": "above",
                "scope": "reservation",
                "scope_ids": [f"unknown-{tag}"],
                "steps": [
                    {
                        "id": "s1",
                        "text": "Identify the sender and reply",
                        "owner": None,
                        "state": "todo",
                    }
                ],
                "evidence": [],
                "reason": "sender not matched to a stay",
            },
            "guest_agent",
        )
        await provider.add_case_event(
            case_id, "assigned", {"team": team, "person": None}, "guest_agent"
        )
        due = due_at(priority, datetime.now(BERLIN)).isoformat()
        await provider.add_case_event(
            case_id,
            "prioritised",
            {"priority": priority, "due_at": due, "why": "unknown sender"},
            "guest_agent",
        )
        UNKNOWN_CASES[key] = case_id
    await _talk(provider, case_id, "guest", channel, text)
    return case_id
