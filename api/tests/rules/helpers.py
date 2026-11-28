from datetime import datetime

from app.contracts import Fact
from app.engine.store import Store

T = datetime.fromisoformat
SNAPSHOT = T("2026-11-28T10:00:00+01:00")


def put_fact(store: Store, entity_id: str, attribute: str, value: str, ts: datetime, **kw) -> None:
    """Append a newer fact, as live input (E10) would."""
    store.insert_facts(
        [
            Fact(
                entity_type=kw.get("entity_type", "other"),
                entity_id=entity_id,
                attribute=attribute,
                value=value,
                ts=ts,
                seq=store.next_seq(),
                source_file=kw.get("source_file", "input"),
                source_id=kw.get("source_id", "test"),
                confidence=1.0,
            )
        ]
    )
