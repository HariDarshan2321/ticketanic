import asyncio

import pytest

from app.agent.context import EngineContextProvider, FixtureContextProvider, get_context_provider
from app.agent.kb_store import MemoryKBStore
from app.contracts import Event
from app.engine.actions import drain_field_events
from app.engine.cases import cases_at
from app.engine.clock import ReplayClock
from app.engine.pipeline import run_pipeline, timers

RSV = "rsv-614d8e71fba3"


@pytest.fixture
def clock(store, pack):
    return ReplayClock(store, pack, pipeline=run_pipeline, timers=timers, drain=drain_field_events)


def _event(kind, text):
    return Event(
        ts="2026-01-01T00:00:00Z",
        seq=0,
        kind=kind,
        entity_ids=[RSV],
        payload={"text": text, "channel": "chat", "claim": True},
        source_file="live:chat",
        source_id="conv",
        actor="guest",
    )


def _above(store, t):
    return {c.case_id for c in cases_at(store, t) if c.status == "open" and c.lane == "above"}


def test_guest_message_reaches_the_radar(clock, store):
    provider = EngineContextProvider(clock, MemoryKBStore())
    clock.ensure_started()
    before = _above(store, clock.t)
    asyncio.run(provider.log_event(_event("guest_msg", "The heater is off")))
    rows = store.query(
        "SELECT payload, actor FROM events WHERE kind = 'guest_msg' "
        "AND has(entity_ids, {r:String}) AND source_file = 'live:chat'",
        {"r": RSV},
    )
    assert len(rows) == 1 and rows[0]["actor"] == "guest" and '"claim": true' in rows[0]["payload"]
    new = _above(store, clock.t) - before
    assert new
    ctx = asyncio.run(provider.load(RSV))
    assert {c.case_id for c in ctx.cases} >= new


def test_case_events_round_trip(clock, store):
    provider = EngineContextProvider(clock, MemoryKBStore())
    asyncio.run(provider.add_case_event("c-test", "guest_told", {"text": "ok"}, "agent"))
    history = asyncio.run(provider.case_history("c-test"))
    assert [e.type for e in history] == ["guest_told"]
    assert history[0].ts == clock.t


def test_bot_message_is_stored_without_opening_cases(clock, store):
    provider = EngineContextProvider(clock, MemoryKBStore())
    clock.ensure_started()
    before = _above(store, clock.t)
    asyncio.run(provider.log_event(_event("bot_msg", "On it")))
    assert _above(store, clock.t) == before
    assert store.query("SELECT 1 FROM events WHERE kind = 'bot_msg' LIMIT 1")


def test_provider_follows_use_fixtures(monkeypatch):
    from app.settings import get_settings

    get_context_provider.cache_clear()
    try:
        monkeypatch.setenv("USE_FIXTURES", "false")
        get_settings.cache_clear()
        assert isinstance(get_context_provider(), EngineContextProvider)
        get_context_provider.cache_clear()
        monkeypatch.setenv("USE_FIXTURES", "true")
        get_settings.cache_clear()
        assert isinstance(get_context_provider(), FixtureContextProvider)
    finally:
        get_context_provider.cache_clear()
        get_settings.cache_clear()
