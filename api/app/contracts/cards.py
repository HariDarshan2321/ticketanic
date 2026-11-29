"""Playbook card and card-record contracts."""

from typing import Literal

from pydantic import Field

from app.contracts.cases import Priority, Scope
from app.contracts.common import Contract, Ts

ApprovalStatus = Literal["draft", "pending", "approved", "rejected"]


class EscalateWhen(Contract):
    not_accepted_minutes: int = Field(gt=0)
    to: str


class StepSpec(Contract):
    """A step with an owner: team key, `guest`, `on_call`, `cleaner_on_site` or `field`."""

    text: str = Field(min_length=1)
    owner: str | None = None


class Card(Contract):
    """A playbook card, as written in api/playbooks/*.yaml."""

    id: str = Field(pattern=r"^[a-z0-9_]+$")
    version: int = Field(ge=1)
    trigger_rule: str = Field(pattern=r"^[RE]\d+$")
    match: dict[str, str] = Field(default_factory=dict)
    scope: Scope
    owner_team: str
    pick_person: Literal["on_call", "cleaner_on_site", "named"]
    priority: Priority
    steps: list[str | StepSpec] = Field(min_length=1)
    guest_line: str | None = None
    escalate_when: EscalateWhen | None = None
    update_guest_every_minutes: int | None = None
    done_when: list[str]
    close_as: Literal["prevented", "closed"]
    source: str


class CardRecord(Contract):
    """A row of the `cards` table plus a plain-language summary for review."""

    card_id: str
    version: int
    status: ApprovalStatus
    approved_by: str | None = None
    ts: Ts
    yaml: str
    card: Card
    summary: str
