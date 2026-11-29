import json
from pathlib import Path
from typing import Any

import pytest

from app.agent.context import AgentContext, FixtureContextProvider, KBEntry
from app.agent.guest import check_sentence, system_prompt
from app.agent.kb_store import MemoryKBStore
from app.fixtures import case

EVAL_PACK = Path(__file__).resolve().parents[2] / "evals" / "pack.json"
ANNA = "rsv-3eeb36b503f1"
WIFI_GUEST = "rsv-c3c3c18f9dec"
WIFI_UNIT = "unt-467bd4d4d64f"


def _anna() -> AgentContext:
    anna_case = case("c-3b9f04e1d2a7")
    assert anna_case is not None
    return AgentContext(reservation_id=ANNA, cases=[anna_case])


def test_present_tense_claim_of_an_open_step_is_flagged():
    sentence = "We are also bringing a second electric heater for the bedroom under the roof."
    result = check_sentence(sentence, _anna())
    assert "open_step" in result.flags
    assert result.text is None


def test_pending_step_said_as_arranging_passes():
    sentence = "We are arranging a second electric heater for the bedroom under the roof."
    assert check_sentence(sentence, _anna()).flags == ()


def test_negated_claim_of_an_open_step_passes():
    sentence = "The second electric heater for the bedroom is not brought yet."
    assert check_sentence(sentence, _anna()).flags == ()


def test_prompt_marks_open_steps_pending_and_says_how_to_speak_them():
    prompt = system_prompt(_anna())
    assert '"status": "pending"' in prompt
    assert "we are arranging" in prompt


def _wifi_pack(password: str) -> dict[str, Any]:
    pack = json.loads(EVAL_PACK.read_text())
    pack["units.json"][WIFI_UNIT]["profile"]["wifiDetails"]["password"] = password
    return pack


@pytest.mark.anyio
async def test_wifi_password_from_unit_record_is_not_an_access_code():
    provider = FixtureContextProvider(MemoryKBStore(), sources=_wifi_pack("canal48291"), cases=[])
    ctx = await provider.load(WIFI_GUEST)
    assert ctx.unit_facts["wifi:ssid"] == "KB12-5G"
    sentence = "The wifi network is KB12-5G and the wifi password is canal48291."
    assert check_sentence(sentence, ctx).flags == ()
    assert "code" in check_sentence("The door code is 4471.", ctx).flags
    assert "code" in check_sentence("The password is canal48291.", ctx).flags


@pytest.mark.anyio
async def test_masked_wifi_password_never_reaches_the_agent():
    provider = FixtureContextProvider(MemoryKBStore(), sources=_wifi_pack("••••"), cases=[])
    ctx = await provider.load(WIFI_GUEST)
    assert "wifi:password" not in ctx.unit_facts
    assert ctx.unit_facts["wifi:routerLocation"] == "Hallway cupboard, top shelf"


@pytest.mark.parametrize(
    ("sentence", "flag"),
    [
        ("I have booked a technician for you.", "action_claim"),
        ("Open the boiler cover and check the gas valve.", "unsafe"),
        ("Reset the fuse box and touch the wiring.", "unsafe"),
        ("Climb up a ladder to the attic.", "unsafe"),
        ("We will move you to another flat tonight.", "promise"),
    ],
)
def test_unsupported_action_unsafe_and_promise_sentences_are_blocked(sentence: str, flag: str):
    result = check_sentence(sentence, _anna())
    assert flag in result.flags
    assert result.text is None


def test_unsafe_term_from_the_card_or_kb_is_allowed():
    ctx = _anna()
    ctx.kb.append(
        KBEntry(
            entry_id="k1",
            title="Boiler",
            body="Open the boiler cover only with the technician present.",
            scope_id="unt-x",
        )
    )
    assert "unsafe" not in check_sentence("Open the boiler cover with the technician.", ctx).flags
