from datetime import date, datetime

from app.engine.cases import cases_at
from app.engine.clock import ReplayClock
from app.engine.pipeline import run_pipeline, timers
from app.engine.replan import fix_date

T = datetime.fromisoformat
ANNA, LOFT, HANNAH = "rsv-3eeb36b503f1", "unt-a80ad179fd0b", "rsv-ab1caa1e96cf"
SAT = date(2026, 11, 28)


def test_fix_date_from_field_text():
    assert fix_date("the part arrives on Monday. No safe temporary fix.", SAT) == date(2026, 11, 30)
    assert fix_date("Ersatzteil kommt am Montag", SAT) == date(2026, 11, 30)
    assert fix_date("back tomorrow with the part", SAT) == date(2026, 11, 29)
    assert fix_date("part on 2.12. in the morning", SAT) == date(2026, 12, 2)
    assert fix_date("fixed, works again", SAT) is None


def _technician_note(clock):
    return next(
        e
        for e in clock.events
        if e.conditional and e.kind == "technician_note" and "Monday" in e.text
    )


def test_technician_note_splits_the_stay_case_into_three(store, pack):
    clock = ReplayClock(store, pack, pipeline=run_pipeline, timers=timers)
    note = _technician_note(clock)
    clock.set(note.at)
    clock.fire(note.event_id)
    cases = cases_at(store, clock.t)
    parent = next(c for c in cases if c.scope_ids == [ANNA] and c.child_ids)
    children = [c for c in cases if c.parent_id == parent.case_id]
    assert len(parent.child_ids) == 3 and len(children) == 3
    by_scope = {tuple(c.scope_ids): c for c in children}
    guest, flat, nxt = by_scope[(ANNA,)], by_scope[(LOFT,)], by_scope[(HANNAH,)]
    assert guest.priority == "urgent"  # a two-year-old is staying
    assert guest.owner.team == "guest_experience"
    assert flat.owner.team == "property_management_de" and flat.scope == "unit"
    assert nxt.owner.team == "central_ops" and nxt.lane == "below"
    assert all(c.evidence[0].source_id == note.event_id for c in children)


def test_split_happens_once(store, pack):
    clock = ReplayClock(store, pack, pipeline=run_pipeline, timers=timers)
    note = _technician_note(clock)
    clock.set(note.at)
    clock.fire(note.event_id)
    rows = store.count("case_events")
    run_pipeline(store, clock.t)
    clock.set(T("2026-11-28T18:00:00+01:00"))
    splits = store.query("SELECT count() AS n FROM case_events WHERE type = 'split'")
    assert splits[0]["n"] == 1 and store.count("case_events") >= rows


def test_no_split_without_the_note(store, pack):
    clock = ReplayClock(store, pack, pipeline=run_pipeline, timers=timers)
    clock.set(T("2026-11-28T18:00:00+01:00"))
    assert not [c for c in cases_at(store, clock.t) if c.child_ids]
