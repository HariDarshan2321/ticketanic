from typing import Literal

from pydantic import Field

from app.contracts.common import Contract, Evidence, Ts

Sender = Literal["guest", "agent", "staff", "field", "bot"]
Channel = Literal["chat", "voice", "whatsapp"]
LiveMode = Literal["auto", "assist"]


class Message(Contract):
    conversation_id: str
    reservation_id: str | None = None
    ts: Ts
    seq: int
    sender: Sender
    channel: Channel
    text: str


class LiveTip(Contract):
    """One Assist-mode suggestion pushed to the staff screen."""

    kind: Literal["fact", "card", "next_sentence", "lookup", "warning"]
    text: str
    translation: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    ts: Ts


class LiveClientMessage(Contract):
    """Browser -> /live/{reservation_id}."""

    type: Literal["transcript_partial", "transcript_final", "set_mode"]
    text: str | None = None
    mode: LiveMode | None = None


class LiveServerMessage(Contract):
    """/live/{reservation_id} -> browser."""

    type: Literal["transcript", "tip", "agent_reply", "handover", "mode"]
    text: str | None = None
    tip: LiveTip | None = None
    mode: LiveMode | None = None
