from datetime import datetime

from app.contracts.common import BERLIN
from app.engine.cards import approved_cards
from app.engine.cases import _site_units, cleaner_on_site, pick_person
from app.loader.hierarchy import Hierarchy

SAT = datetime(2026, 11, 28, 10, 0, tzinfo=BERLIN)
SUN = datetime(2026, 11, 29, 10, 0, tzinfo=BERLIN)
STADTBAHN = "unt-cab3955b7c25"  # departure clean Sun 29.11. (Dario)
HOFGARTEN_FAMILY_7 = "unt-7c8c5824772c"  # departure clean Sat 28.11. (Dario)


def _card(card_id: str):
    return next(c for c in approved_cards() if c.id == card_id)


def test_cleaner_on_the_unit_today(loaded_store):
    assert cleaner_on_site(loaded_store, SUN, [STADTBAHN]) == "Dario Lukić"


def test_no_cleaner_when_no_job_today(loaded_store):
    assert cleaner_on_site(loaded_store, SAT, [STADTBAHN]) is None


def test_cleaner_in_the_same_building(loaded_store, pack):
    h = Hierarchy.from_pack(pack)
    building = h.find(HOFGARTEN_FAMILY_7, "building")
    neighbour = next(u for u in _site_units(h, HOFGARTEN_FAMILY_7) if u != HOFGARTEN_FAMILY_7)
    assert h.find(neighbour, "building") == building
    units = _site_units(h, neighbour)
    assert units[0] == neighbour and HOFGARTEN_FAMILY_7 in units
    assert cleaner_on_site(loaded_store, SAT, units) == "Dario Lukić"


def test_pick_person_prefers_the_cleaner_and_falls_back_to_on_call(loaded_store):
    card = _card("pests_reported")
    assert card.pick_person == "cleaner_on_site"
    assert pick_person(loaded_store, card, SUN, [STADTBAHN]) == "Dario Lukić"
    assert pick_person(loaded_store, card, SAT, [STADTBAHN]) == pick_person(
        loaded_store, _card("pet_request"), SAT
    )


def test_cleaner_first_cards_start_with_the_photo_step():
    for card_id in (
        "apartment_not_clean",
        "pests_reported",
        "mould_reported",
        "broken_item_own_boiler",
    ):
        card = _card(card_id)
        assert card.pick_person == "cleaner_on_site"
        assert card.steps[0] == "cleaner on site checks and sends a photo"
