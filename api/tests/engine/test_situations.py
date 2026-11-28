from app.contracts import Event
from app.engine.derive import facts_from_event
from app.loader.hierarchy import Hierarchy
from app.replay.situations import pending_events, to_event


def _of(pack, situation: str):
    return [e for e in pending_events(pack) if e.event_id.startswith(f"rpl-{situation.lower()}-")]


def test_s01_has_seven_events_four_conditional(pack):
    events = _of(pack, "S01")
    assert len(events) == 7
    assert sum(e.conditional for e in events) == 4
    assert all(e.text.startswith("If ") for e in events if e.conditional)


def test_events_are_sorted_by_time(pack):
    events = pending_events(pack)
    assert [e.at for e in events] == sorted(e.at for e in events)
    assert len({e.event_id for e in events}) == len(events)


def test_device_event_becomes_a_battery_fact(pack):
    battery = next(e for e in _of(pack, "S02") if "battery" in e.text.lower())
    event = to_event(battery, battery.at, 1, Hierarchy.from_pack(pack), [])
    assert isinstance(event, Event) and event.kind == "device"
    assert "unt-04d1cfc2733a" in event.entity_ids  # lock -> unit via hierarchy
    facts = facts_from_event(event, 10)
    assert [(f.entity_id, f.attribute, f.value) for f in facts] == [
        ("sml-a8eb8ee4c426", "battery", "5")
    ]


def test_unreachable_keypad_sets_lock_status(pack):
    item = next(e for e in _of(pack, "S02") if "not reachable" in e.text)
    event = to_event(item, item.at, 1, Hierarchy.from_pack(pack), [])
    assert [(f.attribute, f.value) for f in facts_from_event(event, 1)] == [
        ("status", "unreachable")
    ]
