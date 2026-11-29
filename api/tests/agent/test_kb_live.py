from datetime import datetime

import pytest

from app.agent.context import FixtureContextProvider
from app.agent.guest import AgentSentence, GuestAgent, detect_language
from app.agent.kb_store import MemoryKBStore
from app.agent.llm import LLMRequest, MockLLM
from app.contracts import KBRevision
from app.contracts.common import BERLIN

DANIEL = "rsv-198d6c3f0eda"
LOCK_ENTRY = "kne-c0ef2ad3446e"
DANIEL_UNIT = "unt-04d1cfc2733a"
NEW_BODY = "Smart lock: new keypad on the left wall since 28.11."


def _revision(revision: int, status: str, body: str) -> KBRevision:
    return KBRevision(
        entry_id=LOCK_ENTRY,
        revision=revision,
        title="Studio 11 smart lock",
        body=body,
        links=[DANIEL_UNIT],
        status=status,
        approved_by="Lena Hartmann" if status == "approved" else None,
        evidence=[],
        ts=datetime(2026, 11, 28, 10, tzinfo=BERLIN),
    )


@pytest.mark.anyio
async def test_context_uses_newest_approved_kb_revision_not_pending():
    store = MemoryKBStore()
    store.append_revision(_revision(2, "pending", "PENDING TEXT"))
    provider = FixtureContextProvider(kb_store=store)
    [entry] = [k for k in (await provider.load(DANIEL)).kb if k.entry_id == LOCK_ENTRY]
    assert "keypad outside on the wall" in entry.body

    store.append_revision(_revision(2, "approved", NEW_BODY))
    [entry] = [k for k in (await provider.load(DANIEL)).kb if k.entry_id == LOCK_ENTRY]
    assert entry.body == NEW_BODY


@pytest.mark.anyio
async def test_approved_fix_reaches_the_same_agent_on_its_next_turn():
    store = MemoryKBStore()
    prompts: list[str] = []

    def reply(request: LLMRequest) -> str:
        prompts.append(request.system)
        return "Our team is on it."

    agent = GuestAgent(DANIEL, FixtureContextProvider(kb_store=store), llm=MockLLM(reply))
    [_ async for _ in agent.turn("How do I get in?")]
    store.append_revision(_revision(2, "approved", NEW_BODY))
    [_ async for _ in agent.turn("And the keypad?")]
    assert NEW_BODY not in prompts[0]
    assert NEW_BODY in prompts[1]


@pytest.mark.anyio
async def test_handover_line_follows_the_language_the_guest_writes():
    agent = GuestAgent(DANIEL, FixtureContextProvider(kb_store=MemoryKBStore()))
    spoken = [
        o.text
        async for o in agent.turn("Das Schloss geht nicht, ich will ein Hotel.")
        if isinstance(o, AgentSentence)
    ]
    assert spoken[0].startswith("Ich verstehe, und es tut mir leid.")
    assert spoken[-1] == "Danke für Ihre Geduld. Auf Wiederhören."


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("Das Schloss geht nicht, ich will ein Hotel.", "de"),
        ("The door does not open and my code is wrong", "en"),
        ("Bonjour, la porte ne marche pas", "fr"),
        ("ok", None),
    ],
)
def test_detect_language(text, lang):
    assert detect_language(text) == lang
