import asyncio
from datetime import datetime, timedelta

import pytest

from app.engine.actions import drain_field_events, phone_for
from app.engine.cases import cases_at
from app.engine.clock import ReplayClock
from app.engine.pipeline import run_pipeline, timers
from app.integrations import vonage

T = datetime.fromisoformat
RSV, LOCK = "rsv-198d6c3f0eda", "sml-a8eb8ee4c426"


@pytest.fixture
def clock(store, pack):
    vonage.EVENTS.clear()
    vonage.LAST_TASK.clear()
    vonage.SENT.clear()
    clock = ReplayClock(store, pack, pipeline=run_pipeline, timers=timers, drain=drain_field_events)
    clock.refresh()
    yield clock
    vonage.EVENTS.clear()
    vonage.LAST_TASK.clear()


def _studio(clock):
    return next(
        c for c in cases_at(clock.store, clock.now()) if c.scope_ids == [RSV] and c.lane == "below"
    )


def _reply(number: str, text: str, uid: str):
    msg = vonage.InboundMessage(message_uuid=uid, message_type="text", from_=number, text=text)
    return vonage.text_reply_event(msg)


def test_dispatch_sends_whatsapp_without_codes(clock):
    from app.engine.actions import dispatch

    case, message_id, mocked = dispatch(clock.store, _studio(clock).case_id, clock.now())
    assert mocked and message_id.startswith("mock-")
    sent = vonage.SENT[-1]
    assert sent.case_id == case.case_id and sent.step_id == "s1"
    assert "22:00" in sent.text and "2580" not in sent.text and "1937" not in sent.text
    assert case.steps[0].state == "sent" and case.steps[0].owner == "Sophie Wendt"
    assert case.escalate_at == clock.now() + timedelta(minutes=120)


def test_reply_1_makes_sophie_owner_and_voice_note_prevents(clock):
    from app.engine.actions import dispatch

    case_id = _studio(clock).case_id
    dispatch(clock.store, case_id, clock.now())
    phone = vonage.normalise_number(phone_for(clock.store, "Sophie Wendt", clock.now()))

    _reply(phone, "1", "wa-1")
    clock.refresh()
    case = _studio(clock)
    assert case.owner.person == "Sophie Wendt" and case.escalate_at is None
    assert case.steps[0].state == "accepted"

    clock.set(T("2026-11-28T14:00:00+01:00"))
    asyncio.run(
        vonage.voice_note_event(
            vonage.InboundMessage(message_uuid="wa-2", message_type="audio", from_=phone)
        )
    )
    clock.refresh()
    case = _studio(clock)
    assert case.status == "prevented"
    assert all(s.state == "done" for s in case.steps)
    assert clock.store.facts_at(clock.now())[(LOCK, "battery")] == "100"
    clock.set(T("2026-11-28T23:59:00+01:00"))
    assert _studio(clock).status == "prevented", "stays prevented, no reopen"


def test_not_accepted_escalates_to_the_lead_at_its_time(clock):
    clock.set(T("2026-11-28T18:35:00+01:00"))
    case = _studio(clock)
    escalated = [e for e in case.history if e.type == "escalated"]
    assert len(escalated) == 1
    assert escalated[0].ts == T("2026-11-28T12:00:00+01:00")
    assert case.owner.team == "property_management_lead"
    assert case.owner.person == "Jonas Albrecht"


def test_reply_2_escalates(clock):
    from app.engine.actions import dispatch

    case_id = _studio(clock).case_id
    dispatch(clock.store, case_id, clock.now())
    phone = vonage.normalise_number(phone_for(clock.store, "Sophie Wendt", clock.now()))
    _reply(phone, "2", "wa-3")
    clock.refresh()
    assert _studio(clock).owner.team == "property_management_lead"


def test_reply_is_taken_in_once(clock):
    from app.engine.actions import dispatch

    dispatch(clock.store, _studio(clock).case_id, clock.now())
    phone = vonage.normalise_number(phone_for(clock.store, "Sophie Wendt", clock.now()))
    _reply(phone, "1", "wa-4")
    clock.refresh()
    rows = clock.store.count("case_events")
    clock.refresh()
    assert clock.store.count("case_events") == rows
