from datetime import datetime

import pytest

from app.agent import lookups
from app.agent.context import FixtureContextProvider
from app.agent.copilot import Copilot
from app.agent.kb_store import MemoryKBStore
from app.contracts.common import BERLIN
from app.integrations import tavily
from app.settings import get_settings

HENRIK = "rsv-c3c3c18f9dec"
SAT_10 = datetime(2026, 11, 28, 10, tzinfo=BERLIN)


@pytest.fixture(autouse=True)
def no_keys(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "")
    get_settings.cache_clear()
    lookups._hotel_cache.clear()
    yield
    get_settings.cache_clear()


def _copilot() -> Copilot:
    return Copilot(HENRIK, FixtureContextProvider(kb_store=MemoryKBStore()), now=lambda: SAT_10)


@pytest.mark.anyio
async def test_hotel_request_shows_candidate_hotels_with_urls_near_the_flat():
    tips = await _copilot().tips("The internet is down, can you move me to a hotel?")
    [hotel] = [t for t in tips if t.text.startswith("Candidate hotels")]
    assert "Am Kanalbogen, 12047 Berlin" in hotel.text
    assert hotel.evidence and all(e.url for e in hotel.evidence)


@pytest.mark.anyio
async def test_hotel_search_runs_once_per_case_within_ten_minutes(monkeypatch):
    calls: list[str] = []

    def fake(address: str) -> tavily.SearchResults:
        calls.append(address)
        return tavily.SearchResults(query=address, results=tavily.MOCK_HOTELS, mocked=True)

    monkeypatch.setattr(tavily, "search_hotels", fake)
    copilot = _copilot()
    for _ in range(3):
        await copilot.tips("I want a hotel")
    assert len(calls) == 1


@pytest.mark.anyio
async def test_wifi_problem_names_the_field_person_on_call_on_saturday():
    tips = await _copilot().tips("The internet is down")
    [on_call] = [t for t in tips if t.text.startswith("On call:")]
    assert "Sophie Wendt" in on_call.text
    assert on_call.evidence[0].source_file == "people.json"


def test_guest_communication_on_call_follows_the_shift_hours():
    early = lookups.on_call_tip([], SAT_10)
    late = lookups.on_call_tip([], SAT_10.replace(hour=16))
    assert early and "Lena Hartmann" in early.text
    assert late and "Tomás Ribeiro" in late.text
