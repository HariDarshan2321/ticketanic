"""Card matcher (E6): rule hit -> approved playbook card, by `trigger_rule` + `match`."""

from functools import lru_cache
from pathlib import Path

import yaml

from app.contracts import Card
from app.rules.runner import Hit
from app.settings import get_settings


def load_cards(directory: Path) -> list[Card]:
    return [
        Card.model_validate(yaml.safe_load(p.read_text())) for p in sorted(directory.glob("*.yaml"))
    ]


@lru_cache
def approved_cards() -> tuple[Card, ...]:
    # TODO(A9/A11): include cards approved in the `cards` table, latest version per card_id.
    return tuple(load_cards(get_settings().playbooks_dir))


def match_card(hit: Hit, cards: tuple[Card, ...] | None = None) -> Card | None:
    for card in cards if cards is not None else approved_cards():
        if card.trigger_rule == hit.rule and all(
            hit.data.get(k) == v for k, v in card.match.items()
        ):
            return card
    return None
