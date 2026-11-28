"""Knowledge-base revisions and the fixes that need a named approver."""

from pydantic import Field

from app.contracts.cards import ApprovalStatus
from app.contracts.common import Contract, Evidence, Ts


class KBRevision(Contract):
    entry_id: str
    revision: int = Field(ge=1)
    title: str
    body: str
    links: list[str]
    status: ApprovalStatus
    approved_by: str | None = None
    evidence: list[str] = Field(description="source_file:source_id references.")
    ts: Ts


class KBFix(Contract):
    """A pending knowledge correction: current approved text vs the drafted one."""

    entry_id: str
    reason: str
    rule: str | None = Field(default=None, description="Rule that found the stale fact, e.g. R2.")
    current: KBRevision
    proposed: KBRevision
    evidence: list[Evidence]
