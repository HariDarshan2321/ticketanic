"""Storage interface for the learning loop (A10, A11), plus an in-memory implementation.

Both stores mirror the append-only ClickHouse tables `kb_revisions` and `cards`: a status
change is a new row with the same (id, revision/version); the last appended row wins,
like `argMax(..., seq)`.
"""

from typing import Protocol

from app.contracts import CardRecord, KBFix, KBRevision


class KBStore(Protocol):
    def append_revision(self, revision: KBRevision) -> None: ...

    def revisions(self, entry_id: str) -> list[KBRevision]:
        """Current row per revision number, oldest revision first."""
        ...

    def put_fix(self, fix: KBFix) -> None:
        """Draft metadata (reason, rule, evidence labels) that `kb_revisions` has no columns for."""
        ...

    def fixes(self) -> list[KBFix]: ...

    def entry_ids(self) -> list[str]: ...


class CardStore(Protocol):
    def append_card(self, record: CardRecord) -> None: ...

    def card_records(self, card_id: str | None = None) -> list[CardRecord]:
        """Current row per (card_id, version), ordered by card_id then version."""
        ...


class MemoryKBStore:
    def __init__(self) -> None:
        self._rows: list[KBRevision] = []
        self._fixes: dict[tuple[str, int], KBFix] = {}

    def append_revision(self, revision: KBRevision) -> None:
        self._rows.append(revision.model_copy(deep=True))

    def revisions(self, entry_id: str) -> list[KBRevision]:
        latest = {r.revision: r for r in self._rows if r.entry_id == entry_id}
        return [latest[n].model_copy(deep=True) for n in sorted(latest)]

    def put_fix(self, fix: KBFix) -> None:
        self._fixes[(fix.entry_id, fix.proposed.revision)] = fix.model_copy(deep=True)

    def fixes(self) -> list[KBFix]:
        return [f.model_copy(deep=True) for f in self._fixes.values()]

    def entry_ids(self) -> list[str]:
        return sorted({r.entry_id for r in self._rows})


class MemoryCardStore:
    def __init__(self) -> None:
        self._rows: list[CardRecord] = []

    def append_card(self, record: CardRecord) -> None:
        self._rows.append(record.model_copy(deep=True))

    def card_records(self, card_id: str | None = None) -> list[CardRecord]:
        latest = {(r.card_id, r.version): r for r in self._rows if card_id in (None, r.card_id)}
        return [latest[k].model_copy(deep=True) for k in sorted(latest)]


def latest_approved(store: KBStore, entry_id: str) -> KBRevision | None:
    """What the guest agent may say: the newest approved revision."""
    approved = [r for r in store.revisions(entry_id) if r.status == "approved"]
    return approved[-1] if approved else None
