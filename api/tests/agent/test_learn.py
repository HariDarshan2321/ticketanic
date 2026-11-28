import asyncio
from datetime import datetime

import pytest
import yaml

from app import fixtures
from app.agent import learn
from app.agent.kb_store import MemoryCardStore, MemoryKBStore
from app.contracts import ApprovalRequest, Card, Fact
from app.contracts.common import BERLIN
from app.extract.gemini import GeminiClient, GeminiSettings
from app.main import app

ENTRY = "kne-4ce8284acf81"
HEATING_CASE = "c-3b9f04e1d2a7"
NOW = datetime(2026, 11, 28, 10, 1, tzinfo=BERLIN)


@pytest.fixture
def gemini() -> GeminiClient:
    return GeminiClient(GeminiSettings(fallback=True))


@pytest.fixture
def kb() -> MemoryKBStore:
    store = MemoryKBStore()
    store.append_revision(fixtures.kb_fixes()[0].current)
    return store


@pytest.fixture
def cards() -> MemoryCardStore:
    store = MemoryCardStore()
    store.append_card(next(c for c in fixtures.cards() if c.status == "approved"))
    return store


def _fact(attribute: str, value: str, source_file: str = "cleaning_and_repairs.json") -> Fact:
    return Fact(
        entity_type="unit",
        entity_id="unt-467bd4d4d64f",
        attribute=attribute,
        value=value,
        ts=datetime(2026, 11, 15, 15, 30, tzinfo=BERLIN),
        seq=1,
        source_file=source_file,
        source_id="31906841",
        confidence=0.95,
    )


def _router_hit(source_file: str = "cleaning_and_repairs.json") -> learn.StaleHit:
    return learn.StaleHit(
        entry_id=ENTRY,
        rule="R2",
        reason="Repair job replaced the router; the entry still describes the old one.",
        facts=[
            _fact("router", "FRITZ!Box 5590 Fiber", source_file),
            _fact("wifi_ssid", "KB12-5G", source_file),
        ],
    )


def _approve(name: str = "Lena Hartmann", **kw) -> ApprovalRequest:
    return ApprovalRequest(action=kw.pop("action", "approve"), approver=name, **kw)


def _closed_heating_case():
    case = fixtures.case(HEATING_CASE)
    assert case is not None
    return case.model_copy(update={"status": "closed"})


def test_kb_fix_goes_live_only_after_approval(kb, gemini):
    fix = asyncio.run(learn.draft_kb_fix(_router_hit(), kb, gemini=gemini, now=NOW))
    assert fix.proposed.status == "pending"
    assert fix.proposed.revision == 2
    assert fix.proposed.evidence == ["cleaning_and_repairs.json:31906841"]
    assert "Vodafone Station" in learn.latest_kb(kb, ENTRY).body

    approved = learn.review_kb_fix(kb, ENTRY, _approve(), now=NOW)

    latest = learn.latest_kb(kb, ENTRY)
    assert latest == approved
    assert latest.approved_by == "Lena Hartmann"
    assert "KB12-5G" in latest.body and "Vodafone Station" not in latest.body
    assert learn.list_kb_fixes(kb, "pending") == []
    assert [f.entry_id for f in learn.list_kb_fixes(kb, "approved")] == [ENTRY]


def test_guest_claim_cannot_draft_kb_fix(kb, gemini):
    with pytest.raises(learn.GuestClaimError):
        asyncio.run(learn.draft_kb_fix(_router_hit("conversations.json"), kb, gemini=gemini))
    assert learn.list_kb_fixes(kb, "pending") == []


def test_redrafting_returns_the_open_fix(kb, gemini):
    first = asyncio.run(learn.draft_kb_fix(_router_hit(), kb, gemini=gemini, now=NOW))
    again = asyncio.run(learn.draft_kb_fix(_router_hit(), kb, gemini=gemini, now=NOW))
    assert again == first
    assert len(kb.revisions(ENTRY)) == 2


def test_edit_replaces_body(kb, gemini):
    asyncio.run(learn.draft_kb_fix(_router_hit(), kb, gemini=gemini, now=NOW))
    edited = learn.review_kb_fix(kb, ENTRY, _approve(action="edit", edited_text="WLAN: KB12-5G"))
    assert learn.latest_kb(kb, ENTRY).body == edited.body == "WLAN: KB12-5G"


def test_rejected_fix_never_goes_live(kb, gemini):
    asyncio.run(learn.draft_kb_fix(_router_hit(), kb, gemini=gemini, now=NOW))
    rejected = learn.review_kb_fix(kb, ENTRY, _approve(action="reject"))
    assert rejected.status == "rejected"
    assert learn.latest_kb(kb, ENTRY).revision == 1


@pytest.mark.parametrize("request_", [_approve(name="  "), _approve(action="edit")])
def test_review_needs_approver_and_edited_text(kb, gemini, request_):
    asyncio.run(learn.draft_kb_fix(_router_hit(), kb, gemini=gemini, now=NOW))
    with pytest.raises(ValueError):
        learn.review_kb_fix(kb, ENTRY, request_)


def test_card_drafted_from_closed_case_becomes_active_on_approval(cards, gemini):
    record = asyncio.run(learn.draft_card(_closed_heating_case(), cards, gemini=gemini, now=NOW))
    assert record.status == "draft"
    assert HEATING_CASE in record.card.source
    assert Card.model_validate(yaml.safe_load(record.yaml)) == record.card
    assert record.card_id not in {c.id for c in learn.active_cards(cards)}

    approved = learn.review_card(cards, record.card_id, _approve("Jonas Albrecht"), now=NOW)

    assert approved.approved_by == "Jonas Albrecht"
    assert record.card_id in {c.id for c in learn.active_cards(cards)}
    assert learn.list_cards(cards, "draft") == []


def test_open_case_or_case_with_card_is_not_drafted(cards, gemini):
    open_case = fixtures.case(HEATING_CASE)
    with pytest.raises(ValueError, match="still open"):
        asyncio.run(learn.draft_card(open_case, cards, gemini=gemini))
    with_card = _closed_heating_case().model_copy(update={"card_id": "x"})
    with pytest.raises(ValueError, match="already followed"):
        asyncio.run(learn.draft_card(with_card, cards, gemini=gemini))


@pytest.mark.parametrize(
    ("edited", "error"),
    [("id: [unclosed", "not a valid card"), ("id: other\n", "not a valid card")],
)
def test_card_edit_must_validate(cards, gemini, edited, error):
    record = asyncio.run(learn.draft_card(_closed_heating_case(), cards, gemini=gemini))
    with pytest.raises(ValueError, match=error):
        learn.review_card(cards, record.card_id, _approve(action="edit", edited_text=edited))


def test_card_edit_keeps_id_and_version(cards, gemini):
    record = asyncio.run(learn.draft_card(_closed_heating_case(), cards, gemini=gemini))
    renamed = record.yaml.replace(f"id: {record.card_id}", "id: renamed_card")
    with pytest.raises(ValueError, match="keep its id"):
        learn.review_card(cards, record.card_id, _approve(action="edit", edited_text=renamed))
    edited = record.yaml.replace("priority: urgent", "priority: high")
    approved = learn.review_card(cards, record.card_id, _approve(action="edit", edited_text=edited))
    assert approved.card.priority == "high"
    assert approved.version == record.version


def test_routes_review_through_the_store(client, kb, cards, gemini):
    asyncio.run(learn.draft_kb_fix(_router_hit(), kb, gemini=gemini, now=NOW))
    asyncio.run(learn.draft_card(_closed_heating_case(), cards, gemini=gemini, now=NOW))
    app.dependency_overrides[learn.get_kb_store] = lambda: kb
    app.dependency_overrides[learn.get_card_store] = lambda: cards
    try:
        assert [f["entry_id"] for f in client.get("/kb").json()] == [ENTRY]
        lena = {"action": "approve", "approver": "Lena"}
        blank = client.post(f"/kb/{ENTRY}/approve", json={**lena, "action": "edit"})
        assert blank.status_code == 422
        assert client.post(f"/kb/{ENTRY}/approve", json=lena).json()["status"] == "approved"
        assert client.post(f"/kb/{ENTRY}/approve", json=lena).status_code == 404
        drafts = client.get("/cards?status=draft").json()
        assert [d["card_id"] for d in drafts] == ["heating_failure_own_boiler"]
        card = client.post(
            "/cards/heating_failure_own_boiler/approve",
            json={"action": "approve", "approver": "Jonas"},
        )
        assert card.json()["status"] == "approved"
    finally:
        app.dependency_overrides.clear()
