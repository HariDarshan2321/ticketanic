import asyncio
from dataclasses import replace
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
    assert case.status == "open" and case.fix_reported_by == "Sophie Wendt"
    assert all(s.state == "done" for s in case.steps)
    facts = clock.store.facts_at(clock.now())
    assert facts[(LOCK, "battery_replaced")] == "true"
    assert facts[(LOCK, "battery")] == "9", "no invented device reading"
    clock.set(T("2026-11-28T23:59:00+01:00"))
    assert _studio(clock).status == "open", "a field 'done' never closes the case"


def _fix_reported(clock):
    from app.engine.actions import dispatch

    case_id = _studio(clock).case_id
    dispatch(clock.store, case_id, clock.now())
    phone = vonage.normalise_number(phone_for(clock.store, "Sophie Wendt", clock.now()))
    _reply(phone, "1", "wa-v1")
    clock.set(T("2026-11-28T14:00:00+01:00"))
    asyncio.run(
        vonage.voice_note_event(
            vonage.InboundMessage(message_uuid="wa-v2", message_type="audio", from_=phone)
        )
    )
    clock.refresh()
    return case_id


def test_verify_closes_with_card_close_as(clock):
    from app.engine.actions import verify

    case_id = _fix_reported(clock)
    done = verify(clock.store, case_id, clock.now(), False)
    assert done.status == "prevented"
    assert [e.type for e in done.history][-2:] == ["fix_reported", "closed"]


def test_verify_is_refused_before_a_fix_is_reported(clock):
    from app.engine.actions import ActionError, verify

    with pytest.raises(ActionError, match="no fix reported"):
        verify(clock.store, _studio(clock).case_id, clock.now(), True)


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


@pytest.mark.parametrize(
    ("text", "done"),
    [
        ("Batteries done, keypad green, backup checked.", True),
        ("battery still dead, it doesn't work", False),
        ("nicht erledigt, Batterie fehlt", False),
        ("Batterien gewechselt, alles erledigt", True),
        ("Erledigt, die Heizung läuft wieder", True),
        ("Die Heizung läuft noch nicht", False),
        ("Ich fixte es", True),
        ("I am on my way", False),
    ],
)
def test_keyword_reading_of_voice_notes(text, done):
    from app.engine.actions import keyword_reply

    assert keyword_reply(text)["done"] is done


def test_voice_note_saying_not_done_keeps_the_case_open(clock, monkeypatch):
    from app.engine.actions import dispatch
    from app.integrations import stt

    case_id = _studio(clock).case_id
    dispatch(clock.store, case_id, clock.now())
    phone = vonage.normalise_number(phone_for(clock.store, "Sophie Wendt", clock.now()))

    async def says_no(_audio, _language):
        return "Battery still dead, it doesn't work."

    monkeypatch.setattr(stt, "_backend", says_no)
    asyncio.run(
        vonage.voice_note_event(
            vonage.InboundMessage(message_uuid="wa-9", message_type="audio", from_=phone)
        )
    )
    clock.refresh()
    case = _studio(clock)
    assert case.status == "open"
    assert not any(s.state == "done" for s in case.steps)
    assert (LOCK, "battery_replaced") not in clock.store.facts_at(clock.now())


def test_escalation_fires_at_its_deadline_without_replay_events(store, pack):
    from app.engine.actions import dispatch

    vonage.LAST_TASK.clear()
    clock = ReplayClock(store, pack, pipeline=run_pipeline, timers=timers, drain=drain_field_events)
    clock.events = []  # no replay events to land the pipeline near the deadline
    clock.refresh()
    dispatch(store, _studio(clock).case_id, clock.t)
    clock.set(T("2026-11-28T13:00:00+01:00"))
    escalated = [e for e in _studio(clock).history if e.type == "escalated"]
    assert [e.ts for e in escalated] == [T("2026-11-28T12:00:00+01:00")]


def test_real_mode_never_sends_to_data_pack_numbers(clock, monkeypatch):
    from app.engine.actions import dispatch

    monkeypatch.setattr(vonage, "messages_mocked", lambda: False)
    monkeypatch.setattr(vonage, "client", lambda *_a: pytest.fail("real send to unlisted person"))
    _case, message_id, mocked = dispatch(clock.store, _studio(clock).case_id, clock.now())
    assert mocked and message_id.startswith("mock-")


def test_hermetic_env_clears_dispatch_phones():
    from app.engine.actions import engine_settings

    assert engine_settings().dispatch_phones == ""


def test_escalate_and_close_notify_once_each(clock, monkeypatch):
    from app.engine import actions
    from app.integrations import notify as hub

    sent = []
    monkeypatch.setattr(hub, "notify", lambda e: sent.append(e.kind))
    case_id = _studio(clock).case_id
    actions.escalate(clock.store, case_id, clock.now(), "test")
    actions.close(clock.store, case_id, clock.now(), "done", "closed", "staff")
    assert sent == ["escalated", "closed"]


def test_urgent_open_cases_are_announced_once(clock, monkeypatch):
    from app.engine.pipeline import announce_opened
    from app.integrations import notify as hub

    sent = []
    monkeypatch.setattr(hub, "notify", lambda e: sent.append(e.case_id))
    clock.store.memo.pop("announced", None)
    cases = [c for c in cases_at(clock.store, clock.now()) if c.status == "open"]
    ids = [c.case_id for c in cases]
    announce_opened(clock.store, clock.now(), ids)
    announce_opened(clock.store, clock.now(), ids)
    expected = {c.case_id for c in cases if c.priority in ("urgent", "high")}
    assert expected and sorted(sent) == sorted(expected)


@pytest.mark.parametrize(
    ("languages", "expected"),
    [
        ('["de", "en"]', "de"),
        ('["uk", "ru", "en"]', "en"),
        ('["sw"]', "sw"),
        ('["uk", "ru"]', "en"),
        (None, "en"),
        ("not json", "en"),
    ],
)
def test_language_choice_for_field_text(languages, expected):
    from app.engine.dispatch_text import pick_language

    assert pick_language(languages) == expected


def test_dispatch_text_follows_the_persons_language(clock):
    from app.engine.actions import dispatch, person_language
    from app.engine.dispatch_text import render

    dispatch(clock.store, _studio(clock).case_id, clock.now(), to_person="Sophie Wendt")
    lang = person_language(clock.store, "Sophie Wendt", clock.now())
    assert lang in {"de", "en"}
    assert vonage.SENT[-1].text.splitlines()[-1] == render(lang, "", "", [], None).splitlines()[-1]


def test_render_translates_labels_and_defaults_to_english():
    from app.engine.dispatch_text import render

    assert "Aufgabe: Batterie" in render("de", "T", "Batterie", ["x"], "22:00")
    assert "Fällig: 22:00" in render("de", "T", "a", [], "22:00")
    assert "Kazi: a" in render("sw", "T", "a", [], None)
    assert render("xx", "T", "a", [], None).startswith("T\nTask: a")


def test_case_carries_the_latest_guest_message_with_translation(clock, monkeypatch):
    from app.contracts import Event
    from app.engine import guest_message
    from app.extract.translate import Translation

    case = _studio(clock)
    event = Event(
        ts=clock.now(),
        seq=clock.store.next_seq(),
        kind="guest_msg",
        entity_ids=case.scope_ids,
        payload={"text": "Die Heizung ist kaputt, Code 4711"},
        source_file="t",
        source_id="gm-1",
        actor="guest",
    )
    clock.store.insert_events([event])
    monkeypatch.setattr(
        guest_message,
        "translate_to_english",
        lambda text, sid: Translation(language="German", english="Heating broken, code 4711"),
    )
    got = guest_message.with_guest_message(clock.store, case, clock.now()).guest_message
    assert got and got.language == "German"
    assert "4711" not in got.text and "4711" not in (got.translation or "")


def test_field_conversation_is_in_case_history(clock):
    from app.engine.actions import dispatch
    from app.integrations import stt

    case_id = _studio(clock).case_id
    dispatch(clock.store, case_id, clock.now())
    phone = vonage.normalise_number(phone_for(clock.store, "Sophie Wendt", clock.now()))
    _reply(phone, "1", "wa-5")
    asyncio.run(
        vonage.voice_note_event(
            vonage.InboundMessage(message_uuid="wa-6", message_type="audio", from_=phone)
        )
    )
    clock.refresh()
    history = _studio(clock).history
    sent = next(e.data["text"] for e in history if e.type == "dispatched")
    said = [e.data["field"] for e in history if "field" in e.data]
    assert "2580" not in sent and "1937" not in sent
    assert [(f["kind"], f["text"]) for f in said] == [
        ("reply", "1"),
        ("voice", stt.MOCK_TRANSCRIPT),
    ]


LOFT = "unt-a80ad179fd0b"


def _boiler(clock):
    return next(c for c in cases_at(clock.store, clock.now()) if c.scope_ids == [LOFT])


def test_boiler_steps_carry_their_owners(clock):
    owners = [s.owner for s in _boiler(clock).steps]
    assert owners[0] == "Sophie Wendt" and owners[1] == "guest"
    assert owners[2:7] == ["property_management_de"] * 5
    assert owners[7] == "guest_comm_de_at"


def test_boiler_dispatch_lists_only_the_field_persons_steps(clock):
    from app.engine.actions import ActionError, dispatch

    case_id = _boiler(clock).case_id
    dispatch(clock.store, case_id, clock.now())
    text = vonage.SENT[-1].text
    assert "sends a photo" in text and "Also" not in text
    for other in ("resets the boiler", "compensation", "technician", "owner's"):
        assert other not in text
    with pytest.raises(ActionError):
        dispatch(clock.store, case_id, clock.now(), step_id="s2")
    assert len(vonage.SENT) == 1


def test_boiler_accept_and_voice_note_touch_only_the_field_persons_steps(clock):
    from app.engine.actions import dispatch

    dispatch(clock.store, _boiler(clock).case_id, clock.now())
    phone = vonage.normalise_number(phone_for(clock.store, "Sophie Wendt", clock.now()))
    _reply(phone, "1", "wa-b1")
    clock.refresh()
    states = [s.state for s in _boiler(clock).steps]
    assert states[0] == "accepted" and set(states[1:]) == {"todo"}

    asyncio.run(
        vonage.voice_note_event(
            vonage.InboundMessage(message_uuid="wa-b2", message_type="audio", from_=phone)
        )
    )
    clock.refresh()
    case = _boiler(clock)
    assert case.status == "open" and case.steps[0].state == "done"
    assert {s.state for s in case.steps[1:]} == {"todo"}


def test_voice_note_language_is_auto_detected(clock, monkeypatch):
    from app.engine.actions import dispatch
    from app.integrations import stt

    dispatch(clock.store, _studio(clock).case_id, clock.now())
    phone = vonage.normalise_number(phone_for(clock.store, "Sophie Wendt", clock.now()))
    vonage.LAST_TASK[phone] = replace(vonage.LAST_TASK[phone], language="de")
    seen: list[str | None] = []

    async def record(_audio, language):
        seen.append(language)
        return ""

    monkeypatch.setattr(stt, "_backend", record)
    msg = vonage.InboundMessage(message_uuid="wa-lang", message_type="audio", from_=phone)
    asyncio.run(vonage.voice_note_event(msg))
    assert seen == [None]
