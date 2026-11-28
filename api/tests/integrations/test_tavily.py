from typing import ClassVar

import pytest

from app.integrations import tavily


class FakeClient:
    calls: ClassVar[list[dict]] = []

    def __init__(self, api_key: str):
        assert api_key == "tvly-test"

    def search(self, **kwargs):
        FakeClient.calls.append(kwargs)
        return {
            "results": [
                {"title": "Hotel A", "url": "https://a.example", "content": "near", "score": 0.7},
                {"title": "no url", "content": "dropped"},
            ]
        }


@pytest.fixture
def live(env, monkeypatch):
    env(tavily_api_key="tvly-test")
    FakeClient.calls = []
    monkeypatch.setattr(tavily, "TavilyClient", FakeClient)


def test_mock_without_key(env):
    found = tavily.search_hotels("Lindenstraße 1, Berlin")
    assert found.mocked and len(found.results) == 3
    assert "Lindenstraße 1, Berlin" in found.query


def test_fallback_switch_forces_mock(env):
    env(tavily_api_key="tvly-test", fallback="true")
    assert tavily.search_outage("Vodafone", "10969").mocked


def test_live_hotels_maps_results(live):
    found = tavily.search_hotels("Lindenstraße 1, Berlin")
    assert not found.mocked
    assert [r.url for r in found.results] == ["https://a.example"]
    assert FakeClient.calls[0]["timeout"] == tavily.TIMEOUT_S


def test_live_outage_query(live):
    found = tavily.search_outage("Vodafone", "10969")
    assert "Vodafone" in found.query and "10969" in found.query
    assert found.results[0].snippet == "near"


def test_live_error_returns_empty_not_fixture(live, monkeypatch):
    def boom(self, **kwargs):
        raise TimeoutError

    monkeypatch.setattr(FakeClient, "search", boom)
    found = tavily.search_hotels("x")
    assert found.results == [] and found.error and not found.mocked


def test_evidence_labels_say_candidate():
    result = tavily.MOCK_HOTELS[0]
    evidence = tavily.hotel_evidence(result)
    assert evidence.label.startswith("Candidate hotel: ")
    assert evidence.url == result.url and evidence.source_file == "tavily"
    assert tavily.outage_evidence(tavily.MOCK_OUTAGE[0]).url
