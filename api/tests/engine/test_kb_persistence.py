from datetime import datetime

from app import fixtures
from app.agent import learn
from app.agent.kb_clickhouse import ClickHouseCardStore, ClickHouseKBStore
from app.contracts import ApprovalRequest
from app.contracts.common import BERLIN
from app.engine.store import Store

NOW = datetime(2026, 11, 28, 10, 5, tzinfo=BERLIN)
ENTRY = "kne-4ce8284acf81"


def test_approved_kb_revision_survives_a_restart(store) -> None:
    fix = fixtures.kb_fixes()[0]
    kb = ClickHouseKBStore(store)
    kb.append_revision(fix.proposed)
    learn.review_kb_fix(kb, ENTRY, ApprovalRequest(action="approve", approver="Lena"), now=NOW)

    restarted = ClickHouseKBStore(Store(store.client))
    latest = learn.latest_kb(restarted, ENTRY)
    assert latest is not None and latest.revision == 2 and latest.approved_by == "Lena"
    assert [f.entry_id for f in learn.list_kb_fixes(restarted, "approved")] == [ENTRY]


def test_approved_card_survives_a_restart(store) -> None:
    draft = next(c for c in fixtures.cards() if c.status == "draft")
    cards = ClickHouseCardStore(store)
    cards.append_card(draft)
    learn.review_card(cards, draft.card_id, ApprovalRequest(action="approve", approver="Lena"))

    restarted = ClickHouseCardStore(Store(store.client))
    assert [c.id for c in learn.active_cards(restarted)] == [draft.card_id]


def test_real_mode_uses_clickhouse_stores(no_fixtures, monkeypatch, store) -> None:
    monkeypatch.setattr("app.engine.store.get_store", lambda: store)
    assert isinstance(learn.get_kb_store(), ClickHouseKBStore)
    assert isinstance(learn.get_card_store(), ClickHouseCardStore)
    assert ENTRY in learn.get_kb_store().entry_ids()  # loaded from the data pack
