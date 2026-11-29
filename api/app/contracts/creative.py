"""Night-shift brief and bot truth meter."""

from pydantic import Field

from app.contracts.common import Contract, Evidence, Ts


class NightBrief(Contract):
    at: Ts
    text: str = Field(description="Spoken brief; never contains door or keybox codes.")
    sentences: list[str]
    dropped: int = Field(description="Sentences the guard removed.")
    evidence: list[Evidence]


class TruthChat(Contract):
    conversation_id: str
    scenario: str | None
    guest: str
    auto_reply: str
    arbio_wrong: bool
    contradiction: Evidence | None
    eval_cases: list[str]
    ticketanic_wrong: bool | None = Field(
        description="null when no recorded eval covers this chat."
    )
    kb_fix_id: str | None


class TruthMeter(Contract):
    chats: int
    arbio_wrong: int
    ticketanic_graded: int
    ticketanic_wrong: int | None
    flipped_after_kb_fix: int | None = Field(description="null when no linked KB fix is approved.")
    rows: list[TruthChat]
