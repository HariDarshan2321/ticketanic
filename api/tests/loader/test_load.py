from datetime import datetime

from app.engine.store import Store
from app.loader.load import build_rows, load
from app.loader.pack import Pack

LOCK = "sml-a8eb8ee4c426"
UNIT = "unt-04d1cfc2733a"
RESERVATION = "rsv-198d6c3f0eda"


def _distinct(store: Store, sql: str) -> int:
    return int(store.query(sql)[0]["n"])


def test_counts_match_meta(loaded_store: Store, pack: Pack):
    counts = pack.meta["counts"]
    q = loaded_store.query
    facts_per_file = {
        r["source_file"]: r["n"]
        for r in q("SELECT source_file, uniqExact(entity_id) AS n FROM facts GROUP BY source_file")
    }
    events_per_file = {
        r["source_file"]: r["n"]
        for r in q("SELECT source_file, uniqExact(source_id) AS n FROM events GROUP BY source_file")
    }
    assert facts_per_file["properties.json"] == counts["properties.json"]
    assert facts_per_file["units.json"] >= counts["units.json"]
    assert events_per_file["reservations.json"] == counts["reservations.json"]
    assert events_per_file["cleaning_and_repairs.json"] == counts["cleaning_and_repairs.json"]
    assert events_per_file["emails.json"] == counts["emails.json"]
    assert facts_per_file["people.json"] == counts["people.json"]
    assert loaded_store.count("kb_revisions") == counts["knowledge.json"]
    conversations = "SELECT uniqExact(entity_id) AS n FROM facts WHERE entity_type = 'conversation'"
    assert _distinct(loaded_store, conversations) == counts["conversations.json"]
    locks = counts["smart_locks.json"]
    lock_facts = "SELECT uniqExact(entity_id) AS n FROM facts WHERE entity_type = 'lock'"
    code_facts = "SELECT uniqExact(entity_id) AS n FROM facts WHERE entity_type = 'access_code'"
    assert _distinct(loaded_store, lock_facts) == locks["devices"]
    assert _distinct(loaded_store, code_facts) == locks["accessCodes"]


def test_rerun_gives_same_row_counts(store: Store, pack: Pack):
    first = {t: store.count(t) for t in ("events", "facts", "kb_revisions", "messages")}
    again = load(store, pack.data_dir)
    assert again == first
    assert all(first.values())


def test_build_rows_is_deterministic(pack: Pack):
    a, b = build_rows(pack), build_rows(pack)
    assert [e.model_dump() for e in a.events] == [e.model_dump() for e in b.events]
    seqs = [e.seq for e in a.events] + [f.seq for f in a.facts]
    assert len(seqs) == len(set(seqs)), "seq is a global counter"


def test_lock_and_reservation_facts(loaded_store: Store, pack: Pack):
    facts = loaded_store.facts_at(pack.snapshot)
    assert facts[(LOCK, "battery")] == "9"
    assert facts[(LOCK, "provider")] == "vendor_b"
    assert facts[(LOCK, "unit")] == UNIT
    assert facts[(RESERVATION, "unit")] == UNIT
    assert facts[(RESERVATION, "arrival")] == "2026-11-28"
    assert facts[(RESERVATION, "eta")] == "23:30"
    assert facts[(RESERVATION, "guests")] == "1"


def test_facts_are_not_visible_before_they_are_known(loaded_store: Store):
    before = loaded_store.facts_at(datetime.fromisoformat("2026-11-01T00:00:00+01:00"))
    assert (RESERVATION, "unit") not in before  # booked on 9 Nov


def test_backup_code_comes_from_two_sources(loaded_store: Store):
    rows = loaded_store.query(
        "SELECT source_file, value FROM facts WHERE entity_id = {u:String} "
        "AND attribute = 'backup_code' ORDER BY source_file",
        {"u": UNIT},
    )
    assert [r["source_file"] for r in rows] == ["knowledge.json", "units.json"]
    assert rows[0]["value"] != rows[1]["value"]


def test_events_carry_ancestors_and_timezone(loaded_store: Store):
    row = loaded_store.query(
        "SELECT ts, entity_ids FROM events WHERE source_id = {r:String} AND kind = 'booking'",
        {"r": RESERVATION},
    )[0]
    assert row["entity_ids"][:2] == [RESERVATION, UNIT]
    assert row["entity_ids"][-1].startswith("cty-")
    assert row["ts"].utcoffset() is not None
