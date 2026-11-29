from app.engine.cases import cases_at
from app.engine.pipeline import run_pipeline
from app.rules.runner import run_rules
from app.rules.thanks import keyword_thanks
from tests.rules.helpers import SNAPSHOT, T, put_fact


def _e9(store, t):
    return run_rules(store, t, only=("E9",))


def test_thirteen_cases_from_fourteen_unread_chats(loaded_store, pack):
    unread = [c for c in pack["conversations.json"] if c["hasUnreadMessages"]]
    hits = _e9(loaded_store, SNAPSHOT)
    assert len(unread) == 14 and len(hits) == 13
    assert all(h.data["lane"] == "above" for h in hits)
    assert {h.data["owner_team"] for h in hits} == {"guest_comm_de_at"}
    assert "rsv-614d8e71fba3" not in {h.scope_ids[0] for h in hits}  # "Danke, war super!"


def test_unread_chats_land_above_the_water_line(store):
    run_pipeline(store, SNAPSHOT)
    above = [c for c in cases_at(store, SNAPSHOT) if c.lane == "above" and c.status == "open"]
    assert len(above) == 13
    anna = next(c for c in above if c.scope_ids == ["rsv-3eeb36b503f1"])
    assert anna.title.startswith("Anna")
    assert anna.owner.team == "guest_comm_de_at"
    assert any(e.source_file == "conversations.json" for e in anna.evidence)


def test_reading_the_chat_closes_its_case(store, pack):
    conv = next(
        c for c in pack["conversations.json"] if c["reservationResourceId"] == "rsv-3eeb36b503f1"
    )
    run_pipeline(store, SNAPSHOT)
    later = T("2026-11-28T10:30:00+01:00")
    put_fact(store, conv["id"], "has_unread", "false", later, entity_type="conversation")
    run_pipeline(store, later)
    case = next(
        c
        for c in cases_at(store, later)
        if c.scope_ids == ["rsv-3eeb36b503f1"] and c.lane == "above"
    )
    assert case.status == "closed"


def test_keyword_thanks():
    assert keyword_thanks("Danke, war super!")
    assert keyword_thanks("Thanks a lot!")
    assert not keyword_thanks("Thank you. One heater for the whole apartment?")
    assert not keyword_thanks("Thanks, but the shower is not working")


def test_thanks_filter_never_calls_gemini_live(monkeypatch):
    from app.engine import extraction
    from app.rules.thanks import is_thanks

    calls = []
    monkeypatch.setattr(extraction, "run_extractor", lambda *a, **k: calls.append(a))
    is_thanks.cache_clear()
    assert is_thanks("no-recording-id", "Thanks a lot!") is True
    assert is_thanks("no-recording-id-2", "The heating is broken, please help") is False
    assert calls == []
