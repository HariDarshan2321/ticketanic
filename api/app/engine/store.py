"""Append-only access to the ClickHouse tables. Rows are inserted, never updated."""

import json
import threading
from collections.abc import Sequence
from datetime import datetime
from functools import lru_cache
from typing import Any

from clickhouse_connect.driver.client import Client

from app.contracts import CaseEvent, Event, Fact
from app.db.client import FACTS_AT_SQL, TABLES, get_client

EVENT_COLS = ("ts", "seq", "kind", "entity_ids", "payload", "source_file", "source_id", "actor")
FACT_COLS = (
    "entity_type",
    "entity_id",
    "attribute",
    "value",
    "ts",
    "seq",
    "source_file",
    "source_id",
    "confidence",
)
CASE_COLS = ("case_id", "ts", "seq", "type", "data", "actor")
KB_COLS = (
    "entry_id",
    "revision",
    "title",
    "body",
    "links",
    "status",
    "approved_by",
    "evidence",
    "ts",
    "seq",
)
MESSAGE_COLS = ("conversation_id", "reservation_id", "ts", "seq", "sender", "channel", "text")


def dumps(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, default=str)


class Store:
    def __init__(self, client: Client) -> None:
        self.client = client
        self._seq: int | None = None
        self._lock = threading.Lock()
        # Ids already handled by lazy steps (e.g. email extraction), per store.
        self.memo: dict[str, set[str]] = {}

    # --- sequence -------------------------------------------------------------------------
    def next_seq(self, n: int = 1) -> int:
        """Reserve n global sequence numbers and return the first one."""
        with self._lock:
            if self._seq is None:
                self._seq = max(
                    int(self.client.command(f"SELECT max(seq) FROM {t}") or 0)  # noqa: S608
                    for t in TABLES
                )
            first = self._seq + 1
            self._seq += n
            return first

    def reset_seq(self) -> None:
        with self._lock:
            self._seq = None

    # --- writes ---------------------------------------------------------------------------
    def truncate(self) -> None:
        for table in TABLES:
            self.client.command(f"TRUNCATE TABLE IF EXISTS {table}")
        self.reset_seq()

    def _insert(self, table: str, cols: Sequence[str], rows: list[list[Any]]) -> None:
        if rows:
            self.client.insert(table, rows, column_names=list(cols))

    def insert_events(self, events: Sequence[Event]) -> None:
        rows = [
            [
                e.ts,
                e.seq,
                e.kind,
                e.entity_ids,
                dumps(e.payload),
                e.source_file,
                e.source_id,
                e.actor,
            ]
            for e in events
        ]
        self._insert("events", EVENT_COLS, rows)

    def insert_facts(self, facts: Sequence[Fact]) -> None:
        rows = [
            [
                f.entity_type,
                f.entity_id,
                f.attribute,
                f.value,
                f.ts,
                f.seq,
                f.source_file,
                f.source_id,
                f.confidence,
            ]
            for f in facts
        ]
        self._insert("facts", FACT_COLS, rows)

    def insert_case_events(self, events: Sequence[CaseEvent]) -> None:
        rows = [[e.case_id, e.ts, e.seq, e.type, dumps(e.data), e.actor] for e in events]
        self._insert("case_events", CASE_COLS, rows)

    def insert_rows(self, table: str, cols: Sequence[str], rows: list[list[Any]]) -> None:
        self._insert(table, cols, rows)

    # --- reads ----------------------------------------------------------------------------
    def query(self, sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        return list(self.client.query(sql, parameters=params or {}).named_results())

    def count(self, table: str) -> int:
        if table not in TABLES:
            raise ValueError(f"unknown table {table}")
        return int(self.client.command(f"SELECT count() FROM {table}"))  # noqa: S608

    def facts_at(self, t: datetime) -> dict[tuple[str, str], str]:
        return {
            (r["entity_id"], r["attribute"]): r["value"] for r in self.query(FACTS_AT_SQL, {"t": t})
        }

    def has_event(self, source_file: str, source_id: str) -> bool:
        rows = self.query(
            "SELECT count() AS n FROM events "
            "WHERE source_file = {f:String} AND source_id = {i:String}",
            {"f": source_file, "i": source_id},
        )
        return bool(rows and rows[0]["n"])


@lru_cache
def get_store() -> Store:
    return Store(get_client())
