import pytest

from app.agent.context import FixtureContextProvider
from app.agent.copilot import Copilot, detect_topics
from app.agent.llm import MockLLM

ANNA = "rsv-3eeb36b503f1"


@pytest.mark.anyio
async def test_anna_hotel_call_gets_fact_card_warning_lookup_and_next_sentence():
    copilot = Copilot(ANNA, FixtureContextProvider(), agent_language="de")
    tips = await copilot.tips("It is so cold, my son is two. Can you book us a hotel?")
    by_kind = {t.kind: t for t in tips}
    assert set(by_kind) == {"fact", "card", "warning", "lookup", "next_sentence"}
    assert any("urgent" in t.text for t in tips if t.kind == "fact")
    assert "Kowalczyk" in by_kind["card"].text
    assert "approve" in by_kind["warning"].text
    assert any("F.28" in t.text for t in tips if t.kind == "lookup")
    nxt = by_kind["next_sentence"]
    assert nxt.text.startswith("I understand")
    assert nxt.translation and nxt.translation.startswith("Ich verstehe")


@pytest.mark.anyio
async def test_same_language_has_no_translation():
    copilot = Copilot(ANNA, FixtureContextProvider(), agent_language="en")
    tips = await copilot.tips("Any news?")
    assert next(t for t in tips if t.kind == "next_sentence").translation is None


@pytest.mark.anyio
async def test_llm_draft_is_used_when_safe_and_dropped_when_it_leaks():
    safe = MockLLM(lambda _: "We are on it. ||| Wir kümmern uns darum.")
    tips = await Copilot(ANNA, FixtureContextProvider(), llm=safe).tips("Any news?")
    nxt = next(t for t in tips if t.kind == "next_sentence")
    assert (nxt.text, nxt.translation) == ("We are on it.", "Wir kümmern uns darum.")

    leaky = MockLLM(lambda _: "The code is 4711. ||| Der Code ist 4711.")
    tips = await Copilot(ANNA, FixtureContextProvider(), llm=leaky).tips("Any news?")
    assert "4711" not in next(t for t in tips if t.kind == "next_sentence").text


@pytest.mark.anyio
async def test_draft_without_llm_returns_none():
    copilot = Copilot(ANNA, FixtureContextProvider())
    assert await copilot._draft(None, "Any news?", "en") is None


def test_detect_topics_multilingual():
    assert detect_topics("Es ist kalt, die Heizung geht nicht") == ["heating"]
    assert detect_topics("Le wifi ne marche pas") == ["wifi"]
    assert "decision" in detect_topics("Queremos otro apartamento")
