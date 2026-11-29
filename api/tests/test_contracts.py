import re
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from app import fixtures
from app.contracts import Card, Case, Event
from app.db.client import SIDE_TABLES, TABLES, schema_statements
from app.settings import get_settings

FOUR_DIGIT_CODE = re.compile(r"(?i)(?<!zip)(code|pin)\D{0,25}\d{4}")


def test_schema_creates_every_table():
    statements = schema_statements()
    created = [re.search(r"CREATE TABLE IF NOT EXISTS (\w+)", s).group(1) for s in statements]
    assert created == [*TABLES, *SIDE_TABLES]


@pytest.mark.parametrize("path", sorted(get_settings().playbooks_dir.glob("*.yaml")), ids=str)
def test_playbook_cards_validate(path: Path):
    card = Card.model_validate(yaml.safe_load(path.read_text()))
    assert card.id == path.stem


def test_card_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        Card.model_validate(
            {
                "id": "x",
                "version": 1,
                "trigger_rule": "R1",
                "scope": "unit",
                "owner_team": "t",
                "pick_person": "on_call",
                "priority": "low",
                "steps": ["a"],
                "done_when": [],
                "close_as": "closed",
                "source": "s",
                "surprise": True,
            }
        )


def test_event_kind_is_closed_set():
    with pytest.raises(ValidationError):
        Event.model_validate(
            {
                "ts": "2026-11-28T10:00:00+01:00",
                "seq": 1,
                "kind": "tweet",
                "entity_ids": [],
                "payload": {},
                "source_file": "f",
                "source_id": "i",
                "actor": "a",
            }
        )


def test_case_needs_timezone():
    raw = fixtures.cases()[0].model_dump(mode="json")
    raw["due_at"] = "2026-11-28T10:00:00"
    with pytest.raises(ValidationError):
        Case.model_validate(raw)


def test_fixtures_load_and_reference_known_sources():
    sources = fixtures.sources()
    for case in fixtures.cases():
        for evidence in case.evidence:
            assert evidence.source_id in sources[evidence.source_file], evidence.label
    assert fixtures.kb_fixes() and fixtures.cards() and fixtures.replay().events


def test_fixture_files_mask_door_codes():
    for path in fixtures.FIXTURE_DIR.glob("*.json"):
        assert not FOUR_DIGIT_CODE.search(path.read_text()), path.name
