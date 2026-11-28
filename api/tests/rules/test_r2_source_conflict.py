import re

from app.rules.runner import run_rules
from tests.rules.helpers import SNAPSHOT, T, put_fact

UNIT = "unt-04d1cfc2733a"
KB_ENTRY = "kne-c0ef2ad3446e"


def _r2(store, t):
    return run_rules(store, t, only=("R2",))


def _backup(hits):
    return [h for h in hits if h.data["attribute"] == "backup_code"]


def test_backup_code_conflict_on_studio(loaded_store):
    [hit] = _backup(_r2(loaded_store, SNAPSHOT))
    assert hit.scope == "unit" and hit.scope_ids == [UNIT]
    assert [(e.source_file, e.source_id) for e in hit.evidence] == [
        ("knowledge.json", KB_ENTRY),
        ("units.json", UNIT),
    ]


def test_evidence_labels_mask_codes(loaded_store):
    for hit in _backup(_r2(loaded_store, SNAPSHOT)):
        for e in hit.evidence:
            assert not re.search(r"\d{4}", e.label), e.label
            assert "ends in" in e.label


def test_router_conflict_from_kb_vs_unit_profile(loaded_store):
    wifi = [h for h in _r2(loaded_store, SNAPSHOT) if h.data["attribute"] == "wifi_ssid"]
    assert [h.scope_ids for h in wifi] == [["unt-467bd4d4d64f"]]


def test_fixed_kb_entry_clears_the_conflict(store, pack):
    unit = next(u for u in pack["units.json"] if u["resourceId"] == UNIT)
    from app.loader.extract import comparable_attributes

    notes_code = comparable_attributes(unit["operationalInfo"]["notes"])["backup_code"]
    fixed_at = T("2026-11-28T12:00:00+01:00")
    put_fact(
        store,
        UNIT,
        "backup_code",
        notes_code,
        fixed_at,
        source_file="knowledge.json",
        source_id=KB_ENTRY,
    )
    assert _backup(_r2(store, T("2026-11-28T11:59:00+01:00")))
    assert _backup(_r2(store, fixed_at)) == []
