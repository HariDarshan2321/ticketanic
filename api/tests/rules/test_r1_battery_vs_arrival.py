import re

from app.rules.runner import RULES, run_rules
from tests.rules.helpers import SNAPSHOT, T, put_fact

LOCK = "sml-a8eb8ee4c426"
UNIT = "unt-04d1cfc2733a"
RSV = "rsv-198d6c3f0eda"


def _r1(store, t):
    return run_rules(store, t, only=("R1",))


def test_fires_for_weak_lock_and_late_arrival_at_snapshot(loaded_store):
    hits = _r1(loaded_store, SNAPSHOT)
    assert [h.scope_ids for h in hits] == [[RSV]]
    hit = hits[0]
    assert hit.scope == "reservation"
    assert hit.data["unit_id"] == UNIT and hit.data["lock_id"] == LOCK
    assert hit.data["battery"] == "9" and hit.data["arrival_time"] == "23:30"
    assert hit.data["deadline"] == "22:00"  # one hour before night cover
    sources = {(e.source_file, e.source_id) for e in hit.evidence}
    assert ("smart_locks.json", LOCK) in sources and ("reservations.json", RSV) in sources
    assert any(e.source_file == "people.json" for e in hit.evidence)


def test_battery_change_removes_the_hit(store):
    put_fact(store, LOCK, "battery", "60", T("2026-11-28T11:00:00+01:00"))
    assert _r1(store, T("2026-11-28T10:59:00+01:00"))
    assert _r1(store, T("2026-11-28T11:00:00+01:00")) == []


def test_critical_battery_event_updates_evidence(store):
    put_fact(
        store, LOCK, "battery", "5", T("2026-11-28T18:30:00+01:00"), source_file="situations.json"
    )
    hit = _r1(store, T("2026-11-28T18:30:00+01:00"))[0]
    assert hit.data["battery"] == "5"
    assert hit.evidence[0].source_file == "situations.json"


def test_daytime_arrival_does_not_fire(store):
    put_fact(store, RSV, "eta", "15:00", T("2026-11-28T10:30:00+01:00"))
    assert _r1(store, T("2026-11-28T10:30:00+01:00")) == []


def test_only_on_the_arrival_day_including_its_night(loaded_store):
    assert _r1(loaded_store, T("2026-11-27T20:00:00+01:00")) == []
    assert _r1(loaded_store, T("2026-11-29T00:30:00+01:00")), "still arrival night"
    assert _r1(loaded_store, T("2026-11-29T09:00:00+01:00")) == []


def test_rule_sql_has_no_fixed_ids():
    for rule in RULES:
        assert not re.search(r"(rsv|unt|sml|bld|prp|cty|kne)-[0-9a-f]{12}|S\d\d", rule.sql)


def test_malformed_eta_does_not_break_the_rules(store):
    put_fact(store, RSV, "eta", "late evening", T("2026-11-28T10:30:00+01:00"))
    hits = run_rules(store, T("2026-11-28T10:30:00+01:00"))
    assert not [h for h in hits if h.rule == "R1"]
    assert [h for h in hits if h.rule == "R2"], "R2 still runs"
