import re

import pytest

from app.agent.context import FixtureContextProvider
from app.agent.guest import AgentSentence, GuestAgent
from app.agent.kb_store import MemoryKBStore
from app.agent.learn import review_kb_fix
from app.agent.llm import LLMRequest, MockLLM
from app.contracts import ApprovalRequest
from app.fixtures import kb_fixes

HENRIK = "rsv-c3c3c18f9dec"
ROUTER_ENTRY = "kne-4ce8284acf81"


def _store_with_pending_router_fix() -> MemoryKBStore:
    store = MemoryKBStore()
    fix = next(f for f in kb_fixes() if f.entry_id == ROUTER_ENTRY)
    store.append_revision(fix.current)
    store.append_revision(fix.proposed)
    store.put_fix(fix)
    return store


def _router_from_kb(request: LLMRequest) -> str:
    match = re.search(r"Router: ([^,\\]+)", request.system)
    return f"Please restart the {match.group(1)}." if match else "HANDOVER: no router entry"


@pytest.mark.anyio
async def test_henrik_context_has_unit_and_router_kb():
    ctx = await FixtureContextProvider(kb_store=MemoryKBStore()).load(HENRIK)
    assert ctx.guest_name == "Henrik"
    assert ctx.unit_id == "unt-467bd4d4d64f"
    assert ROUTER_ENTRY in {k.entry_id for k in ctx.kb}


@pytest.mark.anyio
async def test_henrik_gets_stale_router_before_approval_and_fritzbox_after():
    store = _store_with_pending_router_fix()
    agent = GuestAgent(HENRIK, FixtureContextProvider(kb_store=store), llm=MockLLM(_router_from_kb))

    async def ask(question: str = "The internet is down.") -> str:
        return " ".join(
            [o.text async for o in agent.turn(question) if isinstance(o, AgentSentence)]
        )

    before = await ask()
    assert "Vodafone Station" in before

    review_kb_fix(store, ROUTER_ENTRY, ApprovalRequest(action="approve", approver="Lena Hartmann"))
    after = await ask("Which router should I restart for the internet?")
    assert "FRITZ!Box" in after
    assert "Vodafone" not in after
