"""Ops assistant: staff talk to an agent about cases and command actions."""

from typing import Literal

from pydantic import Field

from app.contracts.common import Contract

OpsTool = Literal[
    "list_cases",
    "get_case",
    "who_is_on_call",
    "search_kb",
    "assign_owner",
    "dispatch",
    "escalate",
    "add_note",
    "close_case",
    "approve_kb_fix",
]


class OpsToolCall(Contract):
    name: OpsTool
    label: str = Field(description="Short human chip text, e.g. 'Dispatched Sophie Wendt'.")
    ok: bool
    write: bool = False
    case_id: str | None = None


class OpsPending(Contract):
    """A write the assistant wants to run; executes only after an explicit yes."""

    tool: OpsTool
    args: dict[str, str]
    prompt: str
    case_id: str | None = None


class OpsTurnRequest(Contract):
    text: str = Field(default="", max_length=2000)
    conversation_id: str | None = Field(default=None, max_length=64)
    confirm: bool | None = Field(
        default=None, description="Answer to the pending write: true runs it, false cancels it."
    )
    case_id: str | None = Field(default=None, description="Case the staff member has open.")


class OpsTurnResponse(Contract):
    conversation_id: str
    reply: str
    tool_calls: list[OpsToolCall]
    pending: OpsPending | None = None
    case_ids: list[str] = Field(default_factory=list)
    latency_ms: int


class OpsLiveClientMessage(Contract):
    type: Literal["text", "transcript_final", "confirm", "cancel"]
    text: str | None = Field(default=None, max_length=2000)
    case_id: str | None = None


class OpsLiveServerMessage(Contract):
    type: Literal["ready", "transcript_partial", "transcript", "turn", "audio", "error"]
    text: str | None = None
    turn: OpsTurnResponse | None = None
    audio: str | None = Field(default=None, description="Base64 PCM16 mono.")
    sample_rate: int | None = None
    latency_ms: int | None = None
