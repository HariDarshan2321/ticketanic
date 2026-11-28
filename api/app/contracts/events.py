"""Append-only event and fact rows, as stored in ClickHouse."""

from typing import Any, Literal

from pydantic import Field

from app.contracts.common import Contract, Ts

EventKind = Literal[
    "booking",
    "guest_msg",
    "bot_msg",
    "staff_msg",
    "email",
    "job",
    "device",
    "call",
    "field_reply",
    "field_voice",
    "staff_input",
    "kb_change",
    "card_change",
]


class Event(Contract):
    ts: Ts
    seq: int = Field(ge=0, description="Global counter; tie-breaker for equal ts.")
    kind: EventKind
    entity_ids: list[str] = Field(description="rsv-/unt-/bld-/prp-/cty-/sml- ids.")
    payload: dict[str, Any] = Field(description="Stored as a JSON string in ClickHouse.")
    source_file: str
    source_id: str
    actor: str


class Fact(Contract):
    entity_type: str
    entity_id: str
    attribute: str
    value: str
    ts: Ts
    seq: int = Field(ge=0)
    source_file: str
    source_id: str
    confidence: float = Field(ge=0, le=1)
