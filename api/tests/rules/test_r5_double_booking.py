from app.engine.cases import cases_at
from app.engine.pipeline import run_pipeline
from app.rules.runner import run_rules
from tests.rules.helpers import SNAPSHOT, T, put_fact

UNIT = "unt-467bd4d4d64f"
KLINE = "rsv-e4c67947410e"
TANAKA = "rsv-35d51096e409"


def _r5(store, t):
    return run_rules(store, t, only=("R5",))


def test_s08_two_paid_bookings_overlap_before_any_guest_writes(loaded_store):
    [hit] = _r5(loaded_store, SNAPSHOT)
    assert hit.scope_ids == [KLINE, TANAKA]
    assert hit.data["unit_id"] == UNIT and hit.data["overlap_from"] == "2026-12-04"


def test_not_before_the_second_booking_exists(loaded_store):
    assert _r5(loaded_store, T("2026-11-26T22:00:00+01:00")) == []


def test_unpaid_or_cancelled_booking_is_not_a_double_booking(store):
    put_fact(store, TANAKA, "payment_state", "pending", SNAPSHOT, entity_type="reservation")
    assert _r5(store, SNAPSHOT) == []
    put_fact(store, TANAKA, "payment_state", "paid", SNAPSHOT, entity_type="reservation")
    put_fact(store, TANAKA, "state", "cancelled", SNAPSHOT, entity_type="reservation")
    assert _r5(store, SNAPSHOT) == []


def test_case_spans_both_reservations_and_follows_the_move_card(store):
    run_pipeline(store, SNAPSHOT)
    case = next(c for c in cases_at(store, SNAPSHOT) if c.scope_ids == [KLINE, TANAKA])
    assert case.card_id == "move_guest_double_booking" and case.owner.team == "guest_comm_de_at"
    assert case.priority == "high"


def test_double_booking_does_not_join_another_case_on_the_same_flat(store):
    run_pipeline(store, SNAPSHOT)
    others = [c for c in cases_at(store, SNAPSHOT) if c.scope_ids == [UNIT]]
    assert others and all(e.source_id not in (KLINE, TANAKA) for c in others for e in c.evidence)
