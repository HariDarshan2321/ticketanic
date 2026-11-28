from app.engine.cases import cases_at
from app.engine.pipeline import run_pipeline
from app.rules.runner import run_rules
from tests.rules.helpers import SNAPSHOT, T, put_fact

CARLOS, LOFT = "rsv-7d4f21c4d58c", "unt-01c572fed84c"


def _r4(store, t):
    return run_rules(store, t, only=("R4",))


def test_auto_reply_promised_a_broken_washing_machine(loaded_store):
    [hit] = _r4(loaded_store, SNAPSHOT)
    assert hit.scope_ids == [CARLOS] and hit.data["amenity"] == "washing machine"
    assert {e.source_file for e in hit.evidence} == {"conversations.json", "units.json"}
    assert hit.data["owner_team"] == "guest_comm_de_at"


def test_not_before_the_auto_reply(loaded_store):
    assert _r4(loaded_store, T("2026-11-28T08:55:00+01:00")) == []


def test_repaired_amenity_clears_it(store):
    at = T("2026-11-28T11:00:00+01:00")
    put_fact(store, LOFT, "amenity:Washing machine", "operational", at, entity_type="unit")
    assert _r4(store, T("2026-11-28T11:00:00+01:00")) == []


def test_case_opens_below_the_water_line(store):
    run_pipeline(store, SNAPSHOT)
    case = next(
        c for c in cases_at(store, SNAPSHOT) if c.scope_ids == [CARLOS] and c.lane == "below"
    )
    assert case.priority == "high" and "washing machine" in case.title
