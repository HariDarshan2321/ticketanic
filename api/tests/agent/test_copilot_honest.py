import re

import pytest

from app.agent import copilot as copilot_module
from app.agent.context import AgentContext, FixtureContextProvider
from app.agent.copilot import NEXT_SENTENCE, Copilot
from app.agent.guest import check_sentence
from app.agent.llm import GeminiLLM, MockLLM
from app.routers.live import LiveSession

ANNA = "rsv-3eeb36b503f1"


def test_live_session_copilot_drafts_with_the_default_llm():
    live = LiveSession(None, ANNA, FixtureContextProvider(), "assist", "en", "de", False)  # type: ignore[arg-type]
    assert isinstance(live.copilot.llm, MockLLM | GeminiLLM)


@pytest.mark.parametrize("key", sorted(NEXT_SENTENCE))
def test_templates_assert_no_unverified_action_or_time(key: str):
    empty = AgentContext(reservation_id=ANNA)
    for line in NEXT_SENTENCE[key].values():
        assert check_sentence(line, empty).flags == ()
        assert not re.search(r"\d", line), line
    assert not re.search(r"(?i)being booked|right now|call you back", NEXT_SENTENCE[key]["en"])


@pytest.mark.anyio
async def test_template_that_fails_the_guard_is_replaced(monkeypatch):
    unsafe = {**NEXT_SENTENCE["heating"], "en": "The technician comes at 14:00."}
    monkeypatch.setitem(copilot_module.NEXT_SENTENCE, "heating", unsafe)
    tips = await Copilot(ANNA, FixtureContextProvider(), agent_language="en").tips("It is cold")
    nxt = next(t for t in tips if t.kind == "next_sentence")
    assert "14:00" not in nxt.text


@pytest.mark.anyio
async def test_llm_draft_claiming_an_open_step_falls_back_to_template():
    claim = "We are bringing a second electric heater for the bedroom under the roof."
    llm = MockLLM(lambda _: f"{claim} ||| Wir bringen einen zweiten Heizlüfter.")
    tips = await Copilot(ANNA, FixtureContextProvider(), llm=llm).tips("It is cold")
    nxt = next(t for t in tips if t.kind == "next_sentence")
    assert nxt.text != claim
