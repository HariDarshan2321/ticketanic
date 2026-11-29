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
    "remember",
    "get_unit_history",
    "get_draft_card",
    "message_building_guests",
]

Tone = Literal["light", "serious"]
UiActionType = Literal["filter_radar", "focus_case", "highlight", "open_case"]
HighlightTarget = Literal["steps", "evidence", "owner", "guest_line", "card"]
SourceKind = Literal["case", "evidence", "kb", "record"]
MemoryKind = Literal["preference", "note", "summary"]


class UiAction(Contract):
    """A UI instruction derived from a tool call and its result, never from model text."""

    type: UiActionType
    case_id: str | None = None
    target: HighlightTarget | None = None
    ref: str | None = Field(default=None, description="Step id or evidence 'file/id' to point at.")
    lane: Literal["above", "below"] | None = None
    priority: Literal["urgent", "high", "medium", "low"] | None = None
    team: str | None = None
    owner: str | None = None
    overdue: bool | None = None
    query: str | None = None


class OpsSource(Contract):
    """A record a tool returned; the reply cites it as [n]."""

    n: int
    kind: SourceKind
    ref: str
    label: str
    case_id: str | None = None


class MemoryItem(Contract):
    id: int
    kind: MemoryKind
    text: str
    source_case_id: str | None = None
    ts: str


class MemoryList(Contract):
    items: list[MemoryItem]


class OpsEndRequest(Contract):
    conversation_id: str = Field(max_length=64)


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
    ui_actions: list[UiAction] = Field(default_factory=list)
    sources: list[OpsSource] = Field(default_factory=list)
    searched_cases: int = Field(default=0, description="Cases the tools looked through.")
    tone: Tone = "light"
    latency_ms: int


class OpsLiveClientMessage(Contract):
    type: Literal["text", "transcript_final", "confirm", "cancel"]
    text: str | None = Field(default=None, max_length=2000)
    case_id: str | None = None
    turn_id: int | None = Field(default=None, description="Turn a cancel refers to.")
    heard: str | None = Field(
        default=None, max_length=2000, description="Part of the reply the user heard before cancel."
    )


class OpsLiveServerMessage(Contract):
    type: Literal[
        "ready",
        "transcript_partial",
        "transcript",
        "turn",
        "audio",
        "error",
        "ui_action",
        "tool",
        "cancelled",
    ]
    turn_id: int | None = Field(
        default=None, description="Turn this message belongs to; clients drop stale ones."
    )
    text: str | None = None
    ui_action: UiAction | None = None
    tool: OpsToolCall | None = None
    turn: OpsTurnResponse | None = None
    audio: str | None = Field(default=None, description="Base64 PCM16 mono.")
    sample_rate: int | None = None
    latency_ms: int | None = None
