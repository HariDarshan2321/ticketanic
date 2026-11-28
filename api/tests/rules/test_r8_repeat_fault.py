from app.engine.cards import match_card
from app.engine.cases import cases_at
from app.engine.pipeline import run_pipeline
from app.rules.runner import run_rules
from tests.rules.helpers import SNAPSHOT, T, put_fact

LOFT = "unt-a80ad179fd0b"


def _r8(store, t):
    return run_rules(store, t, only=("R8",))


def test_s01_boiler_fault_is_back_and_matches_own_boiler_card(loaded_store):
    [hit] = _r8(loaded_store, SNAPSHOT)
    assert hit.scope_ids == [LOFT] and hit.data["heating"] == "own_boiler"
    assert ("cleaning_and_repairs.json", "31360996") in {
        (e.source_file, e.source_id) for e in hit.evidence
    }
    card = match_card(hit)
    assert card is not None and card.id == "broken_item_own_boiler"


def test_not_before_the_guest_reports_it(loaded_store):
    assert _r8(loaded_store, T("2026-11-28T07:00:00+01:00")) == []


def test_central_heating_does_not_match_the_boiler_card(store):
    put_fact(store, LOFT, "heating", "central", SNAPSHOT, entity_type="unit")
    [hit] = _r8(store, SNAPSHOT)
    assert hit.data["heating"] == "central" and match_card(hit) is None


def test_case_follows_the_boiler_card(store):
    run_pipeline(store, SNAPSHOT)
    case = next(c for c in cases_at(store, SNAPSHOT) if c.scope_ids == [LOFT])
    assert case.card_id == "broken_item_own_boiler" and case.owner.team == "property_management_de"
