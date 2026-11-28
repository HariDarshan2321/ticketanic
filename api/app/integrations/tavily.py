"""Tavily web search: candidate hotels near a flat and provider outages (A6)."""

import logging
from typing import Any

from pydantic import BaseModel
from tavily import TavilyClient

from app.contracts import Evidence
from app.settings import get_settings

log = logging.getLogger(__name__)

TIMEOUT_S = 10
MAX_RESULTS = 5
SOURCE_FILE = "tavily"


class WebResult(BaseModel):
    title: str
    url: str
    snippet: str
    score: float


class SearchResults(BaseModel):
    query: str
    results: list[WebResult]
    mocked: bool
    error: str | None = None


MOCK_HOTELS = [
    WebResult(
        title="Fixture Hotel Mitte",
        url="https://example.com/fixture-hotel-mitte",
        snippet="Fixture result: family rooms, 1.2 km away.",
        score=0.9,
    ),
    WebResult(
        title="Fixture Apart-Hotel Spree",
        url="https://example.com/fixture-aparthotel-spree",
        snippet="Fixture result: kitchenette, 2.0 km away.",
        score=0.8,
    ),
    WebResult(
        title="Fixture Hostel & Hotel Nord",
        url="https://example.com/fixture-hotel-nord",
        snippet="Fixture result: 24 h reception, 3.1 km away.",
        score=0.7,
    ),
]
MOCK_OUTAGE = [
    WebResult(
        title="Fixture outage map",
        url="https://example.com/fixture-outage-map",
        snippet="Fixture result: reported internet outage in this postcode since 08:10.",
        score=0.8,
    ),
]


def mocked() -> bool:
    s = get_settings()
    return s.fallback or not s.tavily_api_key.get_secret_value()


def _search(query: str, mock: list[WebResult]) -> SearchResults:
    if mocked():
        return SearchResults(query=query, results=mock, mocked=True)
    try:
        client = TavilyClient(api_key=get_settings().tavily_api_key.get_secret_value())
        raw: dict[str, Any] = client.search(
            query=query, max_results=MAX_RESULTS, search_depth="basic", timeout=TIMEOUT_S
        )
    except Exception as err:
        log.warning("tavily search failed: %s", type(err).__name__)
        return SearchResults(query=query, results=[], mocked=False, error="search failed")
    results = [
        WebResult(
            title=r.get("title", ""),
            url=r["url"],
            snippet=r.get("content", ""),
            score=float(r.get("score", 0)),
        )
        for r in raw.get("results", [])
        if r.get("url")
    ]
    return SearchResults(query=query, results=results, mocked=False)


def search_hotels(near_address: str) -> SearchResults:
    return _search(f"hotels with rooms available tonight near {near_address}", MOCK_HOTELS)


def search_outage(provider: str, postcode: str) -> SearchResults:
    return _search(f"{provider} Störung outage {postcode} today", MOCK_OUTAGE)


def hotel_evidence(result: WebResult) -> Evidence:
    """Web results are unverified, so the label always says 'candidate hotel'."""
    return Evidence(
        label=f"Candidate hotel: {result.title}",
        source_file=SOURCE_FILE,
        source_id=result.url,
        url=result.url,
    )


def outage_evidence(result: WebResult) -> Evidence:
    return Evidence(
        label=f"Possible outage: {result.title}",
        source_file=SOURCE_FILE,
        source_id=result.url,
        url=result.url,
    )
