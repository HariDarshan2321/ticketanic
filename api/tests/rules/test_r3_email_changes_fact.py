from app.engine.cases import cases_at
from app.engine.email_facts import ingest_emails, resolve_building
from app.engine.pipeline import run_pipeline
from app.rules.runner import run_rules
from tests.rules.helpers import SNAPSHOT, T

FRONT = "bld-c4dd6b9eba2c"
HEATING_EMAIL = "9acba215-6b9d-4140-afae-b387688639c7"


def _r3(store, t):
    ingest_emails(store, t, set())
    return run_rules(store, t, only=("R3",))


def test_email_names_the_front_building(loaded_store):
    ref = "Lindenhofer Str. 38, Vorderhaus (front building)"
    assert resolve_building(loaded_store, ref, SNAPSHOT) == FRONT
    assert resolve_building(loaded_store, "Lindenhofer Straße 38, HH 3. OG", SNAPSHOT) == (
        "bld-650cdd7b0c00"
    )
    assert resolve_building(loaded_store, "Somewhere else 1", SNAPSHOT) is None


def test_heating_email_opens_a_building_case_with_affected_stays(store):
    [hit] = _r3(store, SNAPSHOT)
    assert hit.scope == "building" and hit.scope_ids == [FRONT]
    assert set(hit.data["attributes"].split(",")) == {"heating", "hot_water"}
    assert hit.data["owner_team"] == "property_management_de" and hit.data["priority"] == "high"
    sources = {(e.source_file, e.source_id) for e in hit.evidence}
    assert ("emails.json", HEATING_EMAIL) in sources
    assert ("reservations.json", "rsv-03585cf0370c") in sources  # Sarah, Balcony 21
    assert ("reservations.json", "rsv-198d6c3f0eda") in sources  # Daniel arrives tonight


def test_not_before_the_email_arrived(store):
    assert _r3(store, T("2026-11-27T18:00:00+01:00")) == []


def test_email_facts_are_extracted_once(store):
    first = ingest_emails(store, SNAPSHOT, set())
    assert first > 0
    assert ingest_emails(store, SNAPSHOT, set()) == 0


def test_pipeline_puts_the_building_case_on_the_radar(store):
    run_pipeline(store, SNAPSHOT)
    building = [c for c in cases_at(store, SNAPSHOT) if c.scope == "building"]
    assert len(building) == 1 and building[0].building_id == FRONT
    assert building[0].card_id == "building_emergency"
    assert building[0].owner.team == "guest_comm_de_at"


def test_central_heating_outage_matches_building_emergency(store):
    from app.engine.cards import match_card

    [hit] = _r3(store, SNAPSHOT)
    assert hit.data["heating"] == "central"
    assert match_card(hit).id == "building_emergency"


def test_heating_kind_from_unit_text():
    from app.loader.load import heating_kind

    assert heating_kind("Gas boiler (Gastherme) Vaillant ecoTEC in the bathroom") == "own_boiler"
    assert heating_kind("Radiators, central heating of the building (HV Brandl)") == "central"
    assert heating_kind(None) is None
