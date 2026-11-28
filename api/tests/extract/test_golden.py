"""Golden extractions: recorded by default, `-m live` re-runs them against Gemini."""

import asyncio
from datetime import date, datetime

import pytest

from app.contracts.common import BERLIN
from app.extract import extractors
from app.extract.gemini import GeminiClient
from tests.extract.samples import (
    COMPENSATION_MSG,
    HEATING_EMAIL,
    ROUTER_JOB,
    SOPHIE,
    THANKS_MSG,
)

CLIENTS = [
    pytest.param("recorded", id="recorded"),
    pytest.param("live", id="live", marks=pytest.mark.live),
]


@pytest.fixture(params=CLIENTS)
def gemini(request: pytest.FixtureRequest) -> GeminiClient:
    return request.getfixturevalue(request.param)


def _at(day: int, hour: int) -> datetime:
    return datetime(2026, 11, day, hour, tzinfo=BERLIN)


def test_heating_email_front_building_off_saturday(gemini):
    result = asyncio.run(
        extractors.email_facts(
            HEATING_EMAIL["subject"],
            HEATING_EMAIL["body"],
            HEATING_EMAIL["receivedAt"],
            source_id=HEATING_EMAIL["id"],
            gemini=gemini,
        )
    )
    heating = next(f for f in result.facts if f.attribute == "heating")
    assert "vorderhaus" in heating.building_ref.lower() or "front" in heating.building_ref.lower()
    assert heating.new_value.lower() in {"off", "no heating", "unavailable"}
    assert heating.valid_from == _at(28, 8)
    assert heating.valid_until == _at(28, 16)
    assert heating.until_is_estimate


def test_router_job_yields_fritzbox_and_ssid(gemini):
    result = asyncio.run(
        extractors.job_note_facts(
            ROUTER_JOB["name"],
            ROUTER_JOB["notes"],
            ROUTER_JOB["unitResourceId"],
            source_id=str(ROUTER_JOB["jobId"]),
            gemini=gemini,
        )
    )
    changed = {c.attribute: c.new_value for c in result.what_changed}
    assert "FRITZ!Box 5590" in changed["router"]
    assert changed["wifi_ssid"] == "KB12-5G"


def test_sophie_on_call_saturday_and_sunday(gemini):
    result = asyncio.run(
        extractors.availability(
            SOPHIE["name"],
            SOPHIE["availability"],
            SOPHIE["city"],
            date(2026, 11, 27),
            source_id=SOPHIE["_id"],
            gemini=gemini,
        )
    )
    assert result.on_call_at(_at(28, 10))
    assert result.on_call_at(_at(29, 23))
    assert not result.on_call_at(_at(27, 12))
    assert not result.on_call_at(_at(30, 12))


def test_compensation_message_is_claims_and_a_staff_promise(gemini):
    result = asyncio.run(
        extractors.message_claims(
            COMPENSATION_MSG["body"],
            "guest",
            COMPENSATION_MSG["date"],
            source_id=COMPENSATION_MSG["id"],
            gemini=gemini,
        )
    )
    assert result.speaker == "guest"
    assert not result.is_thanks
    assert result.claims
    assert any(p.by == "staff" and "compensation" in p.text.lower() for p in result.promises)


def test_thanks_message_is_thanks(gemini):
    result = asyncio.run(
        extractors.message_claims(
            THANKS_MSG["body"],
            "guest",
            THANKS_MSG["date"],
            source_id=THANKS_MSG["id"],
            gemini=gemini,
        )
    )
    assert result.is_thanks
    assert result.promises == []


def test_field_reply_done(gemini):
    result = asyncio.run(
        extractors.field_reply(
            "Batteries changed, 4xAA, lock works. Backup keybox code also works.",
            "change 4xAA lock batteries before 23:00",
            source_id="sample-battery-done",
            gemini=gemini,
        )
    )
    assert result.done
    assert result.issues == []
