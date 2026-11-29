import asyncio
import re
from datetime import datetime

import pytest
from pydantic import BaseModel

from app.agent import learn
from app.agent.kb_store import MemoryKBStore, latest_approved
from app.contracts import ApprovalRequest
from app.engine import learning_cases
from app.engine.actions import close, dispatch, drain_field_events, phone_for, verify
from app.engine.cases import ENGINE, cases_at
from app.engine.clock import ReplayClock
from app.engine.pipeline import run_pipeline, timers
from app.integrations import vonage

T = datetime.fromisoformat
RSV, UNIT = "rsv-198d6c3f0eda", "unt-04d1cfc2733a"


class FakeGemini:
    """Answers like Gemini would; cites the first staff note it was shown unless told otherwise."""

    def __init__(self, **draft: object) -> None:
        self.draft = draft
        self.keys: list[str] = []

    async def generate[T: BaseModel](self, prompt: str, schema: type[T], *, key: str) -> T:
        self.keys.append(key)
        notes = re.findall(r"- \[([^\]]+)\]", prompt)
        base = {
            "worth_adding": True,
            "title": "Studio 11: door keypad",
            "body": "The keypad runs on 4xAA batteries. Change them when it blinks red.",
            "scope": "unit",
            "reason": "A dead battery locks guests out at night.",
            "used": notes[:1],
        }
        return schema(**{**base, **self.draft})


@pytest.fixture
def kb(monkeypatch: pytest.MonkeyPatch) -> MemoryKBStore:
    kb = MemoryKBStore()
    monkeypatch.setattr("app.engine.pipeline.kb_store_for", lambda _s: kb)
    return kb


def use(monkeypatch: pytest.MonkeyPatch, fake: FakeGemini) -> FakeGemini:
    monkeypatch.setattr(learn, "get_gemini", lambda: fake)
    return fake


@pytest.fixture
def clock(store, pack, kb):
    for box in (vonage.EVENTS, vonage.LAST_TASK, vonage.SENT):
        box.clear()
    clock = ReplayClock(store, pack, pipeline=run_pipeline, timers=timers, drain=drain_field_events)
    clock.refresh()
    yield clock
    vonage.EVENTS.clear()
    vonage.LAST_TASK.clear()


def _studio(clock):
    return next(
        c for c in cases_at(clock.store, clock.now()) if c.scope_ids == [RSV] and c.lane == "below"
    )


def _solve_by_field(clock) -> str:
    """S02: Sophie accepts on WhatsApp, reports the fix by voice note, staff verify it."""
    case_id = _studio(clock).case_id
    dispatch(clock.store, case_id, clock.now())
    phone = vonage.normalise_number(phone_for(clock.store, "Sophie Wendt", clock.now()))
    reply = vonage.InboundMessage(message_uuid="wa-1", message_type="text", from_=phone, text="1")
    vonage.text_reply_event(reply)
    clock.set(T("2026-11-28T14:00:00+01:00"))
    note = vonage.InboundMessage(message_uuid="wa-2", message_type="audio", from_=phone)
    asyncio.run(vonage.voice_note_event(note))
    clock.refresh()
    verify(clock.store, case_id, clock.now(), guest_informed=False, actor="Lena Hartmann")
    clock.set(T("2026-11-28T14:01:00+01:00"))
    return case_id


def test_solved_case_suggests_a_new_entry_that_goes_live_only_after_approval(
    clock, kb, monkeypatch
):
    fake = use(monkeypatch, FakeGemini())
    case_id = _solve_by_field(clock)
    assert _studio(clock).status != "open"

    entry_id = learning_cases.entry_id_for(case_id)
    [fix] = [f for f in learn.list_kb_fixes(kb, "pending") if f.entry_id == entry_id]
    assert fix.current.body == learning_cases.NO_ENTRY_YET
    assert fix.proposed.links == [UNIT]
    assert fix.evidence and all(e.source_file == "case_events" for e in fix.evidence)
    assert "Sophie" in fix.evidence[0].label
    assert latest_approved(kb, entry_id) is None, "nothing goes live without an approver"
    assert fake.keys.count(f"kb_add/{case_id}") == 1

    clock.set(T("2026-11-28T14:05:00+01:00"))
    assert fake.keys.count(f"kb_add/{case_id}") == 1, "a solved case is looked at once"

    learn.review_kb_fix(kb, entry_id, ApprovalRequest(action="approve", approver="Lena"))
    live = latest_approved(kb, entry_id)
    assert live is not None and live.approved_by == "Lena"
    assert live.body.startswith("The keypad runs on 4xAA")


def test_nothing_new_learned_means_no_suggestion(clock, kb, monkeypatch):
    use(monkeypatch, FakeGemini(worth_adding=False))
    case_id = _solve_by_field(clock)
    assert not kb.revisions(learning_cases.entry_id_for(case_id))


def test_entry_that_cites_no_real_staff_note_is_dropped(clock, kb, monkeypatch):
    use(monkeypatch, FakeGemini(used=["c-invented#1"]))
    case_id = _solve_by_field(clock)
    assert not kb.revisions(learning_cases.entry_id_for(case_id))


def test_codes_are_masked_in_the_suggestion(clock, kb, monkeypatch):
    use(monkeypatch, FakeGemini(body="The key box code 2580 works; 1937 is old."))
    case_id = _solve_by_field(clock)
    [rev] = kb.revisions(learning_cases.entry_id_for(case_id))
    assert "2580" not in rev.body and "1937" not in rev.body


def test_cases_the_engine_closed_by_itself_teach_nothing(clock, kb, monkeypatch):
    fake = use(monkeypatch, FakeGemini())
    case_id = _studio(clock).case_id
    close(clock.store, case_id, clock.now(), "rule stopped firing", "closed", ENGINE)
    clock.set(T("2026-11-28T10:05:00+01:00"))
    assert f"kb_add/{case_id}" not in fake.keys


def test_staff_close_with_a_reason_suggests_too(clock, kb, monkeypatch):
    use(monkeypatch, FakeGemini())
    case_id = _studio(clock).case_id
    close(
        clock.store,
        case_id,
        clock.now(),
        "Guest got in with the key box in the bike room; keypad batteries changed",
        "closed",
        "Lena",
    )
    clock.set(T("2026-11-28T10:05:00+01:00"))  # the live clock re-runs the engine on its next tick
    [fix] = learn.list_kb_fixes(kb, "pending")
    assert fix.entry_id == learning_cases.entry_id_for(case_id)
    assert "Lena" in fix.evidence[0].label


@pytest.mark.live
def test_live_gemini_turns_a_solved_case_into_a_grounded_suggestion(clock, kb, monkeypatch):
    if not __import__("os").environ.get("GEMINI_API_KEY"):
        pytest.skip("needs GEMINI_API_KEY")
    case_id = _solve_by_field(clock)
    revs = kb.revisions(learning_cases.entry_id_for(case_id))
    if not revs:
        return  # Gemini may decide the case taught nothing new; that is a valid answer
    [fix] = learn.list_kb_fixes(kb, "pending")
    print("\nSUGGESTED:", fix.proposed.title, "\n", fix.proposed.body, "\nWHY:", fix.reason)
    assert fix.evidence and all(e.source_id.startswith(case_id) for e in fix.evidence)
    assert "2580" not in fix.proposed.body and "1937" not in fix.proposed.body
