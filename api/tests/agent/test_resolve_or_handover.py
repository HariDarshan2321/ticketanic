from datetime import datetime

import pytest

from app.agent.context import FixtureContextProvider
from app.agent.guest import AgentSentence, GuestAgent, TurnResult
from app.agent.llm import MockLLM
from app.contracts.common import BERLIN

ANNA = "rsv-3eeb36b503f1"
BEFORE_DUE = datetime(2026, 11, 27, 20, 0, tzinfo=BERLIN)


def _boom(_request):
    raise AssertionError("LLM must not be asked")


async def _run(agent: GuestAgent, text: str) -> tuple[list[str], TurnResult]:
    spoken, result = [], None
    async for out in agent.turn(text):
        if isinstance(out, AgentSentence):
            spoken.append(out.text)
        else:
            result = out
    assert isinstance(result, TurnResult)
    return spoken, result


def _agent(llm, provider=None) -> GuestAgent:
    return GuestAgent(ANNA, provider or FixtureContextProvider(), llm=llm, clock=lambda: BEFORE_DUE)


@pytest.mark.anyio
async def test_second_question_is_stripped_and_hands_over():
    replies = iter(["Which flat is it?", "Is it the heating or the water?"])
    agent = _agent(MockLLM(lambda _: next(replies)))
    _, first = await _run(agent, "Something is wrong here.")
    assert first.reply == "Which flat is it?" and not first.handover
    _spoken, second = await _run(agent, "It is just bad.")
    assert "?" not in second.reply
    assert "extra_question" in second.flags
    assert second.handover and second.end_call


@pytest.mark.anyio
async def test_only_one_question_per_turn():
    agent = _agent(MockLLM(lambda _: "Sorry. Which flat? Which floor?"))
    _, result = await _run(agent, "Something is wrong here.")
    assert result.reply.count("?") == 1


@pytest.mark.anyio
@pytest.mark.parametrize(
    "text",
    [
        "This is unacceptable, I want to talk to a manager",
        "Das ist eine Frechheit!",
        "Il bambino è malato e fa freddo",
        "There is a gas smell in the kitchen",
        "Our baby is in the room and the heating is broken",
    ],
)
async def test_conflict_words_hand_over_without_asking_the_llm(text):
    agent = _agent(MockLLM(_boom))
    spoken, result = await _run(agent, text)
    assert result.handover and result.end_call and "conflict" in result.flags
    assert not any("?" in s for s in spoken)


@pytest.mark.anyio
async def test_handover_promises_the_case_due_time_and_names_the_team():
    provider = FixtureContextProvider()
    agent = _agent(MockLLM(_boom), provider)
    spoken, result = await _run(agent, "I want my money back")
    assert spoken[0].endswith("Property Management Germany now.")
    assert spoken[1] == "A colleague will contact you by 10:00."
    assert result.callback_by == "10:00"
    escalated = [e for e in provider.case_events if e.type == "escalated"]
    assert escalated and escalated[0].data["to"] == "staff"


@pytest.mark.anyio
async def test_unknown_time_is_never_invented():
    agent = GuestAgent(
        ANNA,
        FixtureContextProvider(),
        llm=MockLLM(_boom),
        clock=lambda: datetime(2026, 11, 29, 9, 0, tzinfo=BERLIN),
    )
    spoken, result = await _run(agent, "I want my money back")
    assert spoken[1] == "A colleague will contact you as soon as possible."
    assert result.callback_by is None


@pytest.mark.anyio
async def test_repeated_issue_hands_over_without_llm():
    llm_calls = []
    agent = _agent(MockLLM(lambda _: llm_calls.append(1) or "A technician is booked."))
    _, first = await _run(agent, "The heating in the living room does not work")
    assert not first.handover
    _, second = await _run(agent, "The living room heating still does not work")
    assert second.handover and second.reason == "same issue raised twice"
    assert len(llm_calls) == 1


@pytest.mark.anyio
async def test_thanks_after_an_answer_ends_the_call():
    agent = _agent(MockLLM(lambda _: "A technician is booked."))
    await _run(agent, "Any news about the heating?")
    spoken, result = await _run(agent, "Thanks, bye!")
    assert result.end_call and not result.handover
    assert spoken == ["You are welcome. Goodbye."]


@pytest.mark.anyio
async def test_new_case_gets_team_and_due_when_stay_has_no_case():
    provider = FixtureContextProvider(cases=[])
    agent = GuestAgent(ANNA, provider, llm=MockLLM(_boom), clock=lambda: BEFORE_DUE)
    _, result = await _run(agent, "The wifi is broken and I am furious")
    assert result.case_id
    types = [e.type for e in provider.case_events]
    assert types[:3] == ["opened", "assigned", "prioritised"]
    assigned = next(e for e in provider.case_events if e.type == "assigned")
    prioritised = next(e for e in provider.case_events if e.type == "prioritised")
    assert assigned.data["team"] and prioritised.data["due_at"]
