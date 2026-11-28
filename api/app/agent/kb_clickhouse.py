"""ClickHouse-backed learning-loop stores: append-only rows, latest per id by argMax(seq)."""

import yaml

from app.contracts import Card, CardRecord, Evidence, KBFix, KBRevision
from app.engine.store import KB_COLS, Store

CARD_COLS = ("card_id", "version", "yaml", "status", "approved_by", "ts", "seq")
KB_LATEST_SQL = """
SELECT entry_id, revision,
       argMax(title, seq) AS title, argMax(body, seq) AS body, argMax(links, seq) AS links,
       argMax(status, seq) AS status, argMax(approved_by, seq) AS approved_by,
       argMax(evidence, seq) AS evidence, argMax(ts, seq) AS ts
FROM kb_revisions {where} GROUP BY entry_id, revision ORDER BY entry_id, revision
"""
CARD_LATEST_SQL = """
SELECT card_id, version, argMax(yaml, seq) AS yaml, argMax(status, seq) AS status,
       argMax(approved_by, seq) AS approved_by, argMax(ts, seq) AS ts
FROM cards {where} GROUP BY card_id, version ORDER BY card_id, version
"""


def _evidence(ref: str) -> Evidence:
    file, _, source_id = ref.partition(":")
    return Evidence(label=ref, source_file=file, source_id=source_id)


class ClickHouseKBStore:
    """Fix metadata (reason, rule) has no columns; after a restart it is rebuilt from the rows."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self._fixes: dict[tuple[str, int], KBFix] = {}

    def append_revision(self, revision: KBRevision) -> None:
        r = revision
        row = [
            r.entry_id,
            r.revision,
            r.title,
            r.body,
            r.links,
            r.status,
            r.approved_by or "",
            r.evidence,
            r.ts,
            self.store.next_seq(),
        ]
        self.store.insert_rows("kb_revisions", KB_COLS, [row])

    def _rows(self, entry_id: str | None = None) -> list[KBRevision]:
        where = "WHERE entry_id = {e:String}" if entry_id else ""
        rows = self.store.query(KB_LATEST_SQL.format(where=where), {"e": entry_id or ""})
        return [KBRevision(**{**r, "approved_by": r["approved_by"] or None}) for r in rows]

    def revisions(self, entry_id: str) -> list[KBRevision]:
        return self._rows(entry_id)

    def put_fix(self, fix: KBFix) -> None:
        self._fixes[(fix.entry_id, fix.proposed.revision)] = fix.model_copy(deep=True)

    def fixes(self) -> list[KBFix]:
        found = dict(self._fixes)
        by_entry: dict[str, list[KBRevision]] = {}
        for r in self._rows():
            by_entry.setdefault(r.entry_id, []).append(r)
        for entry_id, rows in by_entry.items():
            for i, r in enumerate(rows):
                earlier = [p for p in rows[:i] if p.status == "approved"]
                if (entry_id, r.revision) in found or not r.evidence or not earlier:
                    continue
                found[(entry_id, r.revision)] = KBFix(
                    entry_id=entry_id,
                    reason="Drafted from newer facts",
                    current=earlier[-1],
                    proposed=r,
                    evidence=[_evidence(ref) for ref in r.evidence],
                )
        return [f.model_copy(deep=True) for f in found.values()]

    def entry_ids(self) -> list[str]:
        rows = self.store.query("SELECT DISTINCT entry_id FROM kb_revisions ORDER BY entry_id")
        return [r["entry_id"] for r in rows]


class ClickHouseCardStore:
    def __init__(self, store: Store) -> None:
        self.store = store
        self._summaries: dict[tuple[str, int], str] = {}

    def append_card(self, record: CardRecord) -> None:
        r = record
        row = [r.card_id, r.version, r.yaml, r.status, r.approved_by or "", r.ts]
        self.store.insert_rows("cards", CARD_COLS, [[*row, self.store.next_seq()]])
        self._summaries[(r.card_id, r.version)] = r.summary

    def card_records(self, card_id: str | None = None) -> list[CardRecord]:
        where = "WHERE card_id = {c:String}" if card_id else ""
        rows = self.store.query(CARD_LATEST_SQL.format(where=where), {"c": card_id or ""})
        return [
            CardRecord(
                **{**r, "approved_by": r["approved_by"] or None},
                card=Card.model_validate(yaml.safe_load(r["yaml"])),
                summary=self._summaries.get((r["card_id"], r["version"]), ""),
            )
            for r in rows
        ]
