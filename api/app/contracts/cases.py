"""Case, step, owner and case-event contracts; a case is a fold of its case events."""

from typing import Any, Literal

from pydantic import Field

from app.contracts.common import Contract, Evidence, Ts

Lane = Literal["below", "above"]
Scope = Literal["reservation", "unit", "building"]
Priority = Literal["urgent", "high", "medium", "low"]
CaseStatus = Literal["open", "prevented", "closed"]
StepState = Literal["todo", "sent", "accepted", "done"]
CaseEventType = Literal[
    "opened",
    "scoped",
    "assigned",
    "prioritised",
    "dispatched",
    "accepted",
    "step_done",
    "replanned",
    "split",
    "evidence_added",
    "guest_told",
    "fix_reported",
    "escalated",
    "closed",
]


class Owner(Contract):
    team: str
    person: str | None = None


class Step(Contract):
    id: str
    text: str
    owner: str | None = None
    state: StepState = "todo"


class CaseEvent(Contract):
    case_id: str
    ts: Ts
    seq: int = Field(ge=0)
    type: CaseEventType
    data: dict[str, Any] = Field(description="Stored as a JSON string in ClickHouse.")
    actor: str


class CaseSummary(Contract):
    """One card on the radar."""

    case_id: str
    title: str
    lane: Lane
    scope: Scope
    scope_ids: list[str]
    parent_id: str | None = None
    priority: Priority
    due_at: Ts | None = None
    owner: Owner
    card_id: str | None = None
    next_step: str | None = None
    status: CaseStatus
    city: str | None = None
    building_id: str | None = None


class GuestMessage(Contract):
    text: str
    language: str | None = Field(default=None, description="Source language, when translated.")
    translation: str | None = Field(default=None, description="English text; null if English.")


class Case(CaseSummary):
    steps: list[Step]
    guest_line: str | None = None
    guest_message: GuestMessage | None = None
    escalate_at: Ts | None = None
    evidence: list[Evidence]
    child_ids: list[str] = Field(default_factory=list)
    fix_reported_by: str | None = Field(
        default=None, description="Field person who reported the fix; staff must verify it."
    )
    history: list[CaseEvent]
