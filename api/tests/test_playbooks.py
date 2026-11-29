from pathlib import Path

import pytest
import yaml

from app.contracts import Card
from app.rules.runner import RULES
from app.settings import get_settings

PLAYBOOKS = get_settings().playbooks_dir
ACTIVE = sorted(PLAYBOOKS.glob("*.yaml"))
DRAFTS = sorted((PLAYBOOKS / "drafts").glob("*.yaml"))
TEAMS = {
    "guest_comm_de_at",
    "property_management_de",
    "property_management_at",
    "guest_experience",
    "central_ops",
    "finops",
}


def _load(path: Path) -> Card:
    return Card.model_validate(yaml.safe_load(path.read_text()))


def _matching(rule: str, facts: dict[str, str]) -> list[str]:
    return [
        card.id
        for card in map(_load, ACTIVE)
        if card.trigger_rule == rule and card.match.items() <= facts.items()
    ]


@pytest.mark.parametrize("path", ACTIVE + DRAFTS, ids=lambda p: p.stem)
def test_card_loads_and_names_a_known_team(path: Path):
    card = _load(path)
    assert card.id == path.stem
    assert card.owner_team in TEAMS


def test_all_a9_cards_exist():
    assert {p.stem for p in ACTIVE} >= {
        "lock_battery_before_arrival",
        "broken_item_own_boiler",
        "wifi_not_working",
        "building_emergency",
        "apartment_not_clean",
        "late_checkout",
        "stay_extension",
        "pests_reported",
        "noise_complaint",
        "pet_request",
        "mould_reported",
        "move_guest_double_booking",
    }
    assert {p.stem for p in DRAFTS} == {"platform_dispute"}


@pytest.mark.parametrize("path", DRAFTS, ids=lambda p: p.stem)
def test_draft_cards_say_what_they_need(path: Path):
    source = _load(path).source
    assert source.startswith(
        ("draft, needs Arbio approval", f"draft, needs rule {_load(path).trigger_rule}")
    )


# R8 is being built on a parallel branch; drop it from here once it is in RULES.
RULES_IN_FLIGHT = {"R8"}


@pytest.mark.parametrize("path", ACTIVE, ids=lambda p: p.stem)
def test_every_active_card_rule_exists(path: Path):
    assert _load(path).trigger_rule in {r.id for r in RULES} | RULES_IN_FLIGHT


@pytest.mark.parametrize(
    ("rule", "facts", "expected"),
    [
        ("R8", {"heating": "own_boiler"}, "broken_item_own_boiler"),  # S01
        ("R1", {"lock_provider": "vendor_b"}, "lock_battery_before_arrival"),  # S02
        ("R3", {"heating": "central"}, "building_emergency"),  # S04
    ],
)
def test_scenario_hit_maps_to_exactly_one_card(rule: str, facts: dict[str, str], expected: str):
    assert _matching(rule, facts) == [expected]


STEP_OWNERS = TEAMS | {"guest", "on_call", "cleaner_on_site", "field"}


@pytest.mark.parametrize("path", ACTIVE + DRAFTS, ids=lambda p: p.stem)
def test_step_owners_are_known_teams_or_roles(path: Path):
    for step in _load(path).steps:
        assert isinstance(step, str) or step.owner in STEP_OWNERS


def test_active_cards_on_one_rule_do_not_overlap():
    cards = list(map(_load, ACTIVE))
    for a in cards:
        for b in cards:
            if a.id < b.id and a.trigger_rule == b.trigger_rule:
                ma, mb = a.match.items(), b.match.items()
                assert not (ma <= mb or mb <= ma), (a.id, b.id)
