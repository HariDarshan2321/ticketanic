"""Messages and the live call WebSocket protocol (client and server frames, tips)."""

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

    type: Literal[
        "transcript",
        "transcript_partial",
        "agent_text",
        "agent_audio",
        "agent_reply",
        "tip",
        "handover",
        "call_end",
        "mode",
        "error",
    ]
    text: str | None = None
    tip: LiveTip | None = None
    mode: LiveMode | None = None
    audio: str | None = Field(default=None, description="base64 PCM16 mono (agent_audio)")
    sample_rate: int | None = None
    latency_ms: int | None = Field(default=None, description="guest stopped -> first agent output")
    callback_by: str | None = Field(
        default=None, description="HH:MM Berlin time staff call back (call_end after a handover)"
    )
