from datetime import datetime

import pytest

from app.engine.cases import apply_hits, cases_at, due_at
from app.engine.clock import ReplayClock
from app.engine.pipeline import run_pipeline
from app.rules.runner import run_rules
from tests.rules.helpers import put_fact

T = datetime.fromisoformat
RSV, UNIT, LOCK = "rsv-198d6c3f0eda", "unt-04d1cfc2733a", "sml-a8eb8ee4c426"


def _open(store, t):
    return [c for c in cases_at(store, t) if c.status == "open"]


def _studio_case(store, t):
    return next(c for c in _open(store, t) if c.scope_ids == [RSV] and c.lane == "below")


def test_r1_and_r2_open_one_studio_case_at_snapshot(store, pack):
    clock = ReplayClock(store, pack, pipeline=run_pipeline)
    clock.ensure_started()
    case = _studio_case(store, clock.start)
    assert case.card_id == "lock_battery_before_arrival"
    assert case.lane == "below" and case.priority == "high"
    assert case.owner.team == "property_management_de" and case.owner.person is None
    assert {s.owner for s in case.steps} == {"Sophie Wendt"}  # suggested until she accepts
    assert case.due_at == T("2026-11-28T12:00:00+01:00")  # high = 2 h
    assert case.building_id == "bld-c4dd6b9eba2c" and case.city == "Berlin"
    assert "22:00" in (case.next_step or "")
    rules = {e.data.get("rule") for e in case.history if e.type in ("opened", "evidence_added")}
    assert rules == {"R1", "R2"}
    files = {e.source_file for e in case.evidence}
    assert {"smart_locks.json", "reservations.json", "people.json", "knowledge.json"} <= files
    assert not [c for c in _open(store, clock.start) if c.scope_ids == [UNIT]], "R2 merged"


def test_pipeline_is_idempotent(store, pack):
    t = T("2026-11-28T10:00:00+01:00")
    run_pipeline(store, t)
    rows = store.count("case_events")
    assert run_pipeline(store, t) == []
    assert store.count("case_events") == rows


def test_critical_battery_adds_evidence_and_stays_open_through_the_night(store, pack):
    clock = ReplayClock(store, pack, pipeline=run_pipeline)
    clock.set(T("2026-11-29T00:30:00+01:00"))
    case = _studio_case(store, clock.now())
    assert any("5 %" in e.label for e in case.evidence)


def test_battery_changed_closes_the_case(store, pack):
    clock = ReplayClock(store, pack, pipeline=run_pipeline)
    clock.ensure_started()
    fixed = T("2026-11-28T14:00:00+01:00")
    put_fact(store, LOCK, "battery", "100", fixed)
    apply_hits(store, fixed, run_rules(store, fixed))
    assert not [c for c in _open(store, fixed) if c.scope_ids == [RSV] and c.lane == "below"]
    closed = next(c for c in cases_at(store, fixed) if c.scope_ids == [RSV] and c.lane == "below")
    assert closed.status == "closed" and closed.history[-1].type == "closed"
    assert _studio_case(store, T("2026-11-28T13:59:00+01:00")), "still open before the fix"


def test_case_titles_and_labels_never_show_codes(store, pack):
    run_pipeline(store, T("2026-11-28T10:00:00+01:00"))
    for case in cases_at(store, T("2026-11-28T10:00:00+01:00")):
        for text in [case.title, *(e.label for e in case.evidence)]:
            assert "2580" not in text and "1937" not in text


@pytest.mark.parametrize(
    ("priority", "expected"),
    [
        ("urgent", "2026-11-28T10:00:00+01:00"),
        ("high", "2026-11-28T12:00:00+01:00"),
        ("medium", "2026-11-28T18:00:00+01:00"),
        ("low", "2026-11-29T10:00:00+01:00"),
    ],
)
def test_sla(priority, expected):
    assert due_at(priority, T("2026-11-28T10:00:00+01:00")) == T(expected)


def test_radar_at_t_does_not_depend_on_how_we_got_there(store):
    late, early = T("2026-11-28T15:00:00+01:00"), T("2026-11-28T12:00:00+01:00")
    run_pipeline(store, late)  # first seen at 15:00
    assert _studio_case(store, late)
    assert not [c for c in _open(store, early) if c.scope_ids == [RSV] and c.lane == "below"]
    run_pipeline(store, early)  # after a rewind the rule already fires at 12:00
    assert _studio_case(store, early)
    assert _studio_case(store, late).history[0].ts == early


def test_case_history_is_masked(store, pack):
    from app.engine.cases import masked

    run_pipeline(store, T("2026-11-28T10:00:00+01:00"))
    for case in cases_at(store, T("2026-11-28T10:00:00+01:00")):
        assert "1937" not in masked(case).model_dump_json()
