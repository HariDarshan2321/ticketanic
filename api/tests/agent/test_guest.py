import json
from pathlib import Path

import pytest

from app.agent.context import AgentContext, FixtureContextProvider
from app.agent.guest import (
    AgentSentence,
    GuestAgent,
    TurnResult,
    check_sentence,
    guest_asks_for_human_decision,
    sentences,
    system_prompt,
)
from app.agent.kb_store import MemoryKBStore
from app.agent.llm import MockLLM
from app.fixtures import case


@pytest.mark.anyio
async def test_property_and_city_kb_reach_the_agent_but_not_ai_ineligible_entries():
    pack = json.loads(EVAL_PACK.read_text())
    provider = FixtureContextProvider(MemoryKBStore(), sources=pack, cases=[])
    ctx = await provider.load("rsv-972e641d2606")
    ids = {k.entry_id for k in ctx.kb}
    assert {"kne-c8bca49063ac", "kne-354d3eb61abf", "kne-940f5a5a1162"} <= ids
    assert ctx.building_id == "bld-c4dd6b9eba2c"
    assert "kne-8cce5f74aeba" not in ids


EVAL_PACK = Path(__file__).resolve().parents[2] / "evals" / "pack.json"
ANNA = "rsv-3eeb36b503f1"
ANNA_CASE = "c-3b9f04e1d2a7"


async def _run(agent: GuestAgent, text: str) -> tuple[list[str], TurnResult]:
    spoken: list[str] = []
    result = None
    async for out in agent.turn(text):
        if isinstance(out, AgentSentence):
            spoken.append(out.text)
        else:
            result = out
    assert isinstance(result, TurnResult)
    return spoken, result


def _ctx(**kw) -> AgentContext:
    anna_case = case(ANNA_CASE)
    assert anna_case is not None
    return AgentContext(reservation_id=ANNA, cases=[anna_case], **kw)


@pytest.mark.anyio
async def test_anna_any_news_cites_the_real_next_step():
    provider = FixtureContextProvider()
    agent = GuestAgent(ANNA, provider)
    spoken, result = await _run(agent, "Any news? It is getting colder.")
    assert not result.handover
    assert result.case_id == ANNA_CASE
    assert "Kowalczyk" in result.reply
    assert "technician is booked" in result.reply
    assert spoken[0].startswith("Hi Anna")
    guest_msgs = [e for e in provider.events if e.kind == "guest_msg"]
    assert guest_msgs[0].payload == {
        "text": "Any news? It is getting colder.",
        "channel": "voice",
        "claim": True,
    }
    assert ANNA in guest_msgs[0].entity_ids
    assert [e.type for e in provider.case_events] == ["guest_told"]


@pytest.mark.anyio
async def test_anna_hotel_request_hands_over_without_calling_the_llm():
    provider = FixtureContextProvider()

    def boom(_request):
        raise AssertionError("LLM must not answer a hotel request")

    agent = GuestAgent(ANNA, provider, llm=MockLLM(boom))
    spoken, result = await _run(agent, "Can you book us a hotel?")
    assert result.handover
    assert "handover_request" in result.flags
    assert (
        spoken[0]
        == "I understand, and I am sorry. I am passing this to Property Management Germany now."
    )
    assert result.end_call
    escalated = [e for e in provider.case_events if e.type == "escalated"]
    assert escalated and escalated[0].case_id == ANNA_CASE
    assert "hotel" in escalated[0].data["summary"]


@pytest.mark.anyio
async def test_llm_handover_marker_hands_over():
    agent = GuestAgent(ANNA, FixtureContextProvider(), llm=MockLLM(lambda _: "HANDOVER: unsure"))
    _, result = await _run(agent, "Where can I park?")
    assert result.handover and result.reason == "unsure"


@pytest.mark.anyio
async def test_code_in_llm_output_is_never_spoken():
    llm = MockLLM(lambda _: "Sure. The keybox code is 4711. Anything else?")
    agent = GuestAgent(ANNA, FixtureContextProvider(), llm=llm)
    spoken, result = await _run(agent, "What is the keybox code?")
    assert "4711" not in result.reply
    assert "code" in result.flags
    assert "Anything else?" not in spoken
    assert "extra_question" in result.flags


@pytest.mark.anyio
async def test_money_in_llm_output_is_blocked_and_hands_over():
    llm = MockLLM(lambda _: "We will refund 50 € for the night. Sorry.")
    agent = GuestAgent(ANNA, FixtureContextProvider(), llm=llm)
    _, result = await _run(agent, "This is not ok.")
    assert "50" not in result.reply and "refund" not in result.reply
    assert result.handover and "money" in result.flags


@pytest.mark.anyio
async def test_llm_failure_hands_over_instead_of_silence():
    def broken(_request):
        raise RuntimeError("down")

    agent = GuestAgent(ANNA, FixtureContextProvider(), llm=MockLLM(broken))
    _, result = await _run(agent, "Any news?")
    assert result.handover and result.reason == "agent unavailable"


@pytest.mark.parametrize(
    "sentence",
    [
        "The door code is 4711.",
        "Your keybox PIN: 2203#.",
        "Der Türcode ist 1 2 3 4 5 6.",
        "Use 739104 at the keypad.",
        "Backup keybox code ••••.",
    ],
)
def test_guardrail_blocks_codes(sentence):
    result = check_sentence(sentence, _ctx(secrets=["739104"]))
    assert result.text is None and "code" in result.flags


@pytest.mark.parametrize(
    "sentence",
    [
        "You get 50 € back.",
        "We can give you EUR 120.",
        "We will refund the night.",
        "Sie bekommen eine Erstattung.",
        "Le remboursement est prévu.",
        "Te damos un descuento.",
        "It costs $30.",
    ],
)
def test_guardrail_blocks_money(sentence):
    result = check_sentence(sentence, _ctx())
    assert result.text is None and result.needs_handover


def test_guardrail_blocks_promises():
    assert "promise" in check_sentence("I promise it is fixed tonight.", _ctx()).flags


def test_guardrail_blocks_times_not_in_case_and_allows_case_times():
    ctx = _ctx()
    assert "time" in check_sentence("The technician comes at 14:30.", ctx).flags
    assert "time" in check_sentence("He comes at 3 pm.", ctx).flags
    assert check_sentence("The earliest slot is today 16:00.", ctx).text is not None
    assert check_sentence("Otherwise Monday at 8 am.", ctx).text is not None


def test_guardrail_allows_plain_answer():
    assert check_sentence("A technician is booked for your flat in 2026.", _ctx()).flags == ()


@pytest.mark.parametrize(
    "text",
    ["Can you book us a hotel?", "Können wir umziehen?", "I want a refund", "Je veux un hôtel"],
)
def test_money_move_hotel_requests_are_detected(text):
    assert guest_asks_for_human_decision(text)


def test_normal_question_is_not_a_handover():
    assert not guest_asks_for_human_decision("Any news? It is getting colder.")


@pytest.mark.anyio
async def test_sentences_split_on_whitespace_only():
    async def tokens():
        for t in ["Hi Anna. The ", "visit is at 16.00 today", "! Ok"]:
            yield t

    assert [s async for s in sentences(tokens())] == [
        "Hi Anna.",
        "The visit is at 16.00 today!",
        "Ok",
    ]


@pytest.mark.anyio
async def test_prefetch_loads_cases_kb_and_unit_facts_once():
    provider = FixtureContextProvider()
    agent = GuestAgent(ANNA, provider)
    first = agent.prefetch()
    assert agent.prefetch() is first
    ctx = await first
    assert [c.case_id for c in ctx.cases] == [ANNA_CASE]
    assert any("Vaillant" in k.title for k in ctx.kb)
    assert ctx.unit_facts["reservation:checkOutTime"] == "11:00"


@pytest.mark.anyio
async def test_new_problem_without_a_case_opens_one_with_the_guest_words():
    provider = FixtureContextProvider()
    agent = GuestAgent("rsv-000000000000", provider, llm=MockLLM(lambda _: "HANDOVER: unsure"))
    assert (await agent.context()).main_case is None
    _spoken, result = await _run(agent, "The radiator in the bedroom is broken and leaking.")
    assert result.handover and result.case_id
    types = [e.type for e in provider.case_events if e.case_id == result.case_id]
    assert types[:3] == ["opened", "assigned", "prioritised"]
    opened = provider.case_events[0].data
    assert "radiator in the bedroom" in opened["evidence"][0]["label"]
    assert provider.case_events[1].data["team"] == "property_management_de"
    assert "will contact you by" in result.reply


@pytest.mark.anyio
async def test_italian_guest_gets_the_italian_handover_line():
    from app.agent.guest import detect_language

    assert detect_language("Ciao, non funziona la porta dell'appartamento") == "it"
    agent = GuestAgent(ANNA, FixtureContextProvider(), llm=MockLLM(lambda _: "x"))
    spoken, _ = await _run(agent, "Buongiorno, potete prenotare un hotel? Non è possibile così")
    assert spoken[0].startswith("Capisco, e mi dispiace.")


@pytest.mark.anyio
async def test_reply_language_follows_the_guest_not_the_booking():
    seen: list[str] = []

    def capture(request):
        seen.append(request.system)
        return "Ok."

    ctx = _ctx(language="es")

    class Provider(FixtureContextProvider):
        async def load(self, reservation_id: str) -> AgentContext:
            return ctx

    agent = GuestAgent(ANNA, Provider(), llm=MockLLM(capture))
    await _run(agent, "Where is the garage entry and where is the remote?")
    assert "('en')" in seen[0]


def test_case_summary_is_given_once_per_call():
    ctx = AgentContext(reservation_id="rsv-1", language="en")
    assert "already told" not in system_prompt(ctx, "en")
    assert "already told" in system_prompt(ctx, "en", case_told=True)
