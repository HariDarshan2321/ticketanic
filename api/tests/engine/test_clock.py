from datetime import datetime, timedelta

import pytest

from app.engine.clock import ReplayClock

T = datetime.fromisoformat


def _situation_rows(store, prefix: str):
    return store.query(
        "SELECT source_id, ts, seq FROM events WHERE source_file = 'situations.json' "
        "AND startsWith(source_id, {p:String}) ORDER BY ts, seq",
        {"p": prefix},
    )


def test_jump_to_2359_fires_s02_events_in_order(store, pack):
    calls: list[datetime] = []
    clock = ReplayClock(store, pack, pipeline=lambda _s, t: calls.append(t) or [])
    state = clock.set(T("2026-11-28T23:59:00+01:00"))

    expected = [e for e in state.events if e.event_id.startswith("rpl-s02-")]
    due = [e.event_id for e in expected if not e.conditional and e.at <= state.t]
    rows = _situation_rows(store, "rpl-s02-")
    assert [r["source_id"] for r in rows] == due
    assert [r["seq"] for r in rows] == sorted(r["seq"] for r in rows)
    assert all(e.fired for e in expected if e.event_id in due)
    assert not any(e.fired for e in expected if e.conditional)
    assert calls == sorted(calls) and calls[0] == clock.start and calls[-1] == state.t


def test_battery_fact_follows_the_clock(store, pack):
    clock = ReplayClock(store, pack)
    lock = ("sml-a8eb8ee4c426", "battery")
    assert store.facts_at(clock.now())[lock] == "9"
    clock.set(T("2026-11-28T19:00:00+01:00"))
    assert store.facts_at(clock.now())[lock] == "5"
    clock.set(T("2026-11-28T12:00:00+01:00"))  # jump back: nothing deleted, just not visible
    assert store.facts_at(clock.now())[lock] == "9"
    clock.set(T("2026-11-28T19:00:00+01:00"))
    assert store.count("events") == len(_situation_rows(store, "rpl-")) + 383


def test_fire_conditional_and_refuse_timed(store, pack):
    clock = ReplayClock(store, pack)
    conditional = next(e for e in clock.events if e.conditional)
    timed = next(e for e in clock.events if not e.conditional)
    with pytest.raises(ValueError):
        clock.fire(timed.event_id)
    clock.set(conditional.at + timedelta(minutes=1))
    state = clock.fire(conditional.event_id)
    assert next(e for e in state.events if e.event_id == conditional.event_id).fired


def test_play_advances_with_wall_clock(store, pack):
    wall = [0.0]
    clock = ReplayClock(store, pack, speed=60.0, wall=lambda: wall[0])
    clock.play(True)
    wall[0] = 60.0  # one wall minute = one replay hour
    assert clock.state().t == clock.start + timedelta(hours=1)
    clock.play(False)
    wall[0] = 120.0
    assert clock.state().t == clock.start + timedelta(hours=1)


def test_live_clock_follows_wall_time(store, pack):
    wall = [0.0]
    clock = ReplayClock(store, pack, live=True, wall=lambda: wall[0])
    wall[0] = 30 * 60.0
    assert clock.now() == clock.start + timedelta(minutes=30)
    clock.refresh()
    assert clock.t == clock.start + timedelta(minutes=30)


def test_live_jump_then_wall_time_keeps_advancing(store, pack):
    wall = [0.0]
    clock = ReplayClock(store, pack, live=True, wall=lambda: wall[0])
    wall[0] = 600.0
    jump = clock.start + timedelta(hours=5)
    clock.set(jump)
    wall[0] = 600.0 + 15 * 60
    clock.refresh()
    assert clock.t == jump + timedelta(minutes=15)


def test_live_play_then_pause_returns_to_wall_time(store, pack):
    wall = [0.0]
    clock = ReplayClock(store, pack, live=True, speed=60.0, wall=lambda: wall[0])
    clock.play(True)
    wall[0] = 60.0
    assert clock.state().t == clock.start + timedelta(hours=1)
    clock.play(False)
    wall[0] = 120.0
    assert clock.now() == clock.start + timedelta(hours=1, minutes=1)


def test_fixture_mode_clock_stays_put(store, pack):
    wall = [0.0]
    clock = ReplayClock(store, pack, wall=lambda: wall[0])
    wall[0] = 3600.0
    clock.refresh()
    assert clock.now() == clock.t == clock.start


def test_live_clock_setting_defaults(monkeypatch):
    from app.settings import Settings

    assert not Settings(use_fixtures=True).live_clock_enabled
    assert Settings(use_fixtures=False).live_clock_enabled
    assert not Settings(use_fixtures=False, live_clock=False).live_clock_enabled
