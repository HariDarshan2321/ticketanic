from datetime import datetime

import pytest
from pydantic import BaseModel

from app import fixtures
from app.agent import learn
from app.agent.kb_store import MemoryCardStore, MemoryKBStore
from app.contracts import Card
from app.contracts.common import BERLIN
from app.engine import actions
from app.engine.cases import cases_at
from app.engine.pipeline import run_pipeline
from app.main import app

SNAPSHOT = datetime(2026, 11, 28, 10, 0, tzinfo=BERLIN)
ROUTER_ENTRY = "kne-4ce8284acf81"


class FakeGemini:
    def __init__(self) -> None:
        self.keys: list[str] = []

    async def generate[T: BaseModel](self, prompt: str, schema: type[T], *, key: str) -> T:
        self.keys.append(key)
        if schema is learn.KBDraft:
            return schema(title="Internet", body="WLAN: KB12-5G", change_summary="router")
        card = next(c.card for c in fixtures.cards()).model_dump()
        return schema(card=Card.model_validate({**card, "id": "drafted"}), summary="drafted")


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeGemini:
    gemini = FakeGemini()
    monkeypatch.setattr(learn, "get_gemini", lambda: gemini)
    return gemini


@pytest.fixture
def stores():
    kb, cards = MemoryKBStore(), MemoryCardStore()
    kb.append_revision(fixtures.kb_fixes()[0].current)
    app.dependency_overrides[learn.get_kb_store] = lambda: kb
    app.dependency_overrides[learn.get_card_store] = lambda: cards
    learn.get_kb_store.cache_clear()
    learn.get_card_store.cache_clear()
    yield kb, cards
    app.dependency_overrides.clear()


@pytest.fixture
def wired(monkeypatch: pytest.MonkeyPatch, stores):
    kb, cards = stores
    monkeypatch.setattr("app.engine.pipeline.kb_store_for", lambda _s: kb)
    monkeypatch.setattr(actions, "card_store_for", lambda _s: cards)
    return kb, cards


def test_knowledge_conflict_drafts_one_kb_fix(store, fake, wired, client) -> None:
    run_pipeline(store, SNAPSHOT)
    run_pipeline(store, SNAPSHOT)
    assert fake.keys.count(f"kb_fix/{ROUTER_ENTRY}") == 1
    pending = client.get("/kb").json()
    assert [f["entry_id"] for f in pending] == [ROUTER_ENTRY]
    assert all(not ev.startswith("conversations") for ev in pending[0]["proposed"]["evidence"])


def test_decided_fix_is_not_drafted_again(store, fake, wired) -> None:
    kb, _ = wired
    run_pipeline(store, SNAPSHOT)
    learn.review_kb_fix(kb, ROUTER_ENTRY, learn.ApprovalRequest(action="approve", approver="L"))
    run_pipeline(store, SNAPSHOT)
    assert fake.keys.count(f"kb_fix/{ROUTER_ENTRY}") == 1


def test_hand_closed_case_without_card_drafts_a_card(store, fake, wired, client) -> None:
    run_pipeline(store, SNAPSHOT)
    case = next(c for c in cases_at(store, SNAPSHOT) if c.card_id is None and c.status == "open")
    actions.close(store, case.case_id, SNAPSHOT, "fixed by phone", "closed", "staff")
    drafts = client.get("/cards", params={"status": "draft"}).json()
    assert len(drafts) == 1 and case.case_id in drafts[0]["card"]["source"]
    assert fake.keys == [k for k in fake.keys if k.startswith("kb_fix/")] + [f"card/{case.case_id}"]
