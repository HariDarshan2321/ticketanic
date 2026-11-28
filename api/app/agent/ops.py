"""Ops assistant: Gemini function calling over ops tools, with a code-enforced confirm gate."""

import asyncio
import json
import logging
import re
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.agent.ops_tools import (
    CASE_ID,
    DECLARATIONS,
    READ_TOOLS,
    WRITE_TOOLS,
    OpsTools,
    ToolError,
    ToolOutcome,
    safe_result,
)
from app.contracts import OpsPending, OpsToolCall, OpsTurnResponse, SessionUser
from app.engine.mask import mask_text
from app.extract.gemini import GeminiMode, GeminiSettings, get_gemini
from app.settings import get_settings

log = logging.getLogger("ticketanic.ops")

MAX_ROUNDS = 4
MAX_CONVERSATIONS = 200
YES = re.compile(r"(?i)^\W*(yes|yeah|yep|ja|confirm(ed)?|do it|go ahead|ok(ay)?|sure)\b")
NO = re.compile(r"(?i)^\W*(no|nope|nein|cancel|stop|don't|do not)\b")
SYSTEM = """You are the Ticketanic ops assistant for apartment operations staff.
Answer short and plain: one to three sentences, suitable to be spoken.
Use the tools for every fact. Only mention case ids that a tool returned; never guess one.
To act (assign, dispatch, escalate, note, close, approve), call the write tool directly;
the system asks the staff member to confirm, so do not ask for confirmation yourself.
Never say door, keybox or wifi codes or passwords. Never promise money to guests."""


class OpsLLM(Protocol):
    async def step(self, steps: list[dict[str, Any]]) -> list[dict[str, Any]]: ...


class GeminiOpsLLM:
    """Interactions API with function tools; steps are passed back in full each round."""

    def __init__(self, model: str | None = None) -> None:
        self.client = get_gemini()
        settings = GeminiSettings()
        # Measured: neon ~6.2 s, hydrogen ~2.5 s per tool round trip; voice needs hydrogen.
        self.model = model or settings.stream_model or get_settings().gemini_model
        self.thinking = settings.stream_thinking_level

    async def step(self, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
        started = time.monotonic()
        async with asyncio.timeout(self.client.settings.timeout_s):
            interaction = await self.client._sdk().aio.interactions.create(
                model=self.model,
                input=steps,
                tools=[{"type": "function", **d} for d in DECLARATIONS],
                system_instruction=SYSTEM,
                generation_config={"thinking_level": self.thinking},
                store=False,
            )
        log.info("ops llm model=%s ms=%d", self.model, (time.monotonic() - started) * 1000)
        return [s.model_dump(mode="json", exclude_none=True) for s in interaction.steps or []]


class ScriptedOpsLLM:
    """Offline planner for CI and keyless demos: keyword intents, then a summary of results."""

    async def step(self, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
        last = steps[-1]
        if last.get("type") == "function_result":
            return [_text(_summarise(last))]
        text = _user_text(last).lower()
        ids = CASE_ID.findall(text)
        cid = ids[0] if ids else _last_case(steps)
        intents = [
            ("dispatch", "dispatch", {"case_id": cid}),
            ("escalate", "escalate", {"case_id": cid}),
            ("close", "close_case", {"case_id": cid, "outcome": "closed"}),
            ("on call", "who_is_on_call", {"team": "property_management"}),
            ("knowledge", "search_kb", {"query": text}),
        ]
        for word, name, args in intents:
            if word in text:
                return [_call(name, args)]
        if ids:
            return [_call("get_case", {"case_id": ids[0]})]
        if any(w in text for w in ("case", "urgent", "open", "radar", "list")):
            args = {"priority": "urgent"} if "urgent" in text else {}
            return [_call("list_cases", args)]
        return [_text("I can list cases, open one, find who is on call, or act on a case.")]


def _text(text: str) -> dict[str, Any]:
    return {"type": "model_output", "content": [{"type": "text", "text": text}]}


def _call(name: str, args: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "function_call",
        "id": f"call_{uuid.uuid4().hex[:8]}",
        "name": name,
        "arguments": args,
    }


def _user_text(step: dict[str, Any]) -> str:
    return " ".join(c.get("text", "") for c in step.get("content") or [] if c.get("type") == "text")


def _last_case(steps: list[dict[str, Any]]) -> str:
    for s in reversed(steps):
        found = CASE_ID.findall(json.dumps(s))
        if found:
            return found[0]
    return ""


def _summarise(result: dict[str, Any]) -> str:
    try:
        data = json.loads(result.get("result") or "{}")
    except ValueError:
        return str(result.get("result"))
    if not isinstance(data, dict):
        return str(data)
    if "cases" in data:
        rows = data["cases"][:3]
        listed = "; ".join(f"{c['case_id']} {c['title']} ({c['priority']})" for c in rows)
        return f"{data['count']} open cases. {listed}." if rows else "No open cases match."
    if "steps" in data:
        owner, nxt = data["owner"], data["next_step"]
        return f"Case {data['case_id']}: {data['title']}. Owner {owner}. Next: {nxt}."
    if "on_call" in data:
        names = ", ".join(p["name"] for p in data["on_call"]) or "nobody"
        return f"On call: {names}."
    if "entries" in data:
        return (
            f"Found {len(data['entries'])} entries and {len(data['pending_fixes'])} pending fixes."
        )
    return str(data.get("error") or data)


def default_ops_llm() -> OpsLLM:
    if get_gemini().mode is GeminiMode.LIVE:
        return GeminiOpsLLM()
    return ScriptedOpsLLM()


@dataclass
class PendingWrite:
    call_id: str
    tool: str
    args: dict[str, str]
    prompt: str
    case_id: str | None


@dataclass
class Conversation:
    id: str
    tools: OpsTools
    steps: list[dict[str, Any]] = field(default_factory=list)
    pending: PendingWrite | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


_CONVERSATIONS: OrderedDict[tuple[str, str], Conversation] = OrderedDict()


def conversation(user: SessionUser, conversation_id: str | None) -> Conversation:
    cid = conversation_id or uuid.uuid4().hex[:16]
    key = (user.name, cid)
    found = _CONVERSATIONS.get(key)
    if found is None:
        found = Conversation(cid, OpsTools(user))
        _CONVERSATIONS[key] = found
        while len(_CONVERSATIONS) > MAX_CONVERSATIONS:
            _CONVERSATIONS.popitem(last=False)
    _CONVERSATIONS.move_to_end(key)
    return found


def reset_conversations() -> None:
    _CONVERSATIONS.clear()


def guard_reply(text: str, seen: set[str]) -> str:
    """Mask codes and drop case ids no tool returned."""
    text = mask_text(text)
    return CASE_ID.sub(lambda m: m.group(0) if m.group(0) in seen else "(unknown case)", text)


def _chip(name: str, outcome: ToolOutcome, write: bool = False) -> OpsToolCall:
    return OpsToolCall(
        name=name, label=outcome.label, ok=outcome.ok, write=write, case_id=outcome.case_id
    )  # type: ignore[arg-type]


def _result_step(call_id: str, name: str, result: str) -> dict[str, Any]:
    return {"type": "function_result", "call_id": call_id, "name": name, "result": result}


class OpsAssistant:
    def __init__(self, llm: OpsLLM | None = None) -> None:
        self.llm = llm or default_ops_llm()

    async def turn(
        self,
        convo: Conversation,
        text: str,
        confirm: bool | None = None,
        case_id: str | None = None,
    ) -> OpsTurnResponse:
        started = time.perf_counter()
        async with convo.lock:
            if case_id:
                convo.tools.seen.add(case_id)
            calls: list[OpsToolCall] = []
            text = text.strip()
            if convo.pending:
                decision = confirm
                if decision is None and YES.match(text):
                    decision = True
                elif decision is None and NO.match(text):
                    decision = False
                if decision is not None or not text:
                    reply = self._decide(convo, bool(decision), calls)
                    return self._response(convo, reply, calls, started)
                self._settle(convo, "Cancelled: the staff member changed the subject.")
            if not text:
                return self._response(convo, "Say or type what you need.", calls, started)
            convo.steps.append({"type": "user_input", "content": [{"type": "text", "text": text}]})
            reply = await self._plan(convo, calls)
            return self._response(convo, reply, calls, started)

    def _settle(self, convo: Conversation, result: str) -> None:
        pending = convo.pending
        if pending:
            convo.steps.append(_result_step(pending.call_id, pending.tool, result))
            convo.pending = None

    def _decide(self, convo: Conversation, yes: bool, calls: list[OpsToolCall]) -> str:
        pending = convo.pending
        if pending is None:
            return "Nothing is waiting for confirmation."
        if not yes:
            self._settle(convo, "Cancelled by the staff member.")
            convo.steps.append(_text("Cancelled."))
            return "Okay, cancelled. Nothing was changed."
        try:
            outcome = convo.tools.run(pending.tool, pending.args)
        except ToolError as exc:
            outcome = ToolOutcome(json.dumps({"error": str(exc)}), str(exc), False, pending.case_id)
        except Exception:
            log.exception("ops write %s failed", pending.tool)
            outcome = ToolOutcome(
                '{"error": "failed"}', f"Could not run {pending.tool}.", False, pending.case_id
            )
        calls.append(_chip(pending.tool, outcome, write=True))
        self._settle(convo, safe_result(outcome.result))
        reply = f"Done. {outcome.label}." if outcome.ok else outcome.label
        convo.steps.append(_text(reply))
        return reply

    async def _plan(self, convo: Conversation, calls: list[OpsToolCall]) -> str:
        for _ in range(MAX_ROUNDS):
            try:
                out = await self.llm.step(list(convo.steps))
            except Exception as exc:
                log.warning("ops llm failed: %s", type(exc).__name__)
                return "Sorry, I could not reach the assistant model. Please try again."
            convo.steps.extend(out)
            fn_calls = [s for s in out if s.get("type") == "function_call"]
            if not fn_calls:
                return " ".join(
                    _user_text(s) for s in out if s.get("type") == "model_output"
                ).strip()
            for call in fn_calls:
                name, args = call.get("name", ""), call.get("arguments") or {}
                if name in WRITE_TOOLS and convo.pending is None:
                    try:
                        clean, prompt, cid = convo.tools.plan(name, args)
                    except ToolError as exc:
                        convo.steps.append(
                            _result_step(call["id"], name, json.dumps({"error": str(exc)}))
                        )
                        calls.append(OpsToolCall(name=name, label=str(exc), ok=False, write=True))  # type: ignore[arg-type]
                        continue
                    convo.pending = PendingWrite(
                        call["id"], name, clean, f"{prompt} Say yes to confirm.", cid
                    )
                    continue
                if name in WRITE_TOOLS:
                    result = json.dumps({"error": "One action at a time; confirm the first one."})
                    convo.steps.append(_result_step(call["id"], name, result))
                    continue
                outcome = self._read(convo, name, args)
                calls.append(_chip(name, outcome))
                convo.steps.append(_result_step(call["id"], name, safe_result(outcome.result)))
            if convo.pending:
                return convo.pending.prompt
        return "That took too many steps. Please ask more specifically."

    def _read(self, convo: Conversation, name: str, args: dict[str, Any]) -> ToolOutcome:
        if name not in READ_TOOLS:
            return ToolOutcome(
                json.dumps({"error": f"Unknown tool {name}."}), f"Unknown tool {name}", False
            )
        try:
            return convo.tools.read(name, args)
        except ToolError as exc:
            return ToolOutcome(json.dumps({"error": str(exc)}), str(exc), False)
        except Exception:
            log.exception("ops tool %s failed", name)
            return ToolOutcome('{"error": "The lookup failed."}', f"{name} failed", False)

    def _response(
        self, convo: Conversation, reply: str, calls: list[OpsToolCall], started: float
    ) -> OpsTurnResponse:
        seen = convo.tools.seen
        reply = guard_reply(reply or "Done.", seen)
        pending = convo.pending
        return OpsTurnResponse(
            conversation_id=convo.id,
            reply=reply,
            tool_calls=calls,
            pending=OpsPending(
                tool=pending.tool,
                args=pending.args,
                prompt=guard_reply(pending.prompt, seen),
                case_id=pending.case_id,
            )  # type: ignore[arg-type]
            if pending
            else None,
            case_ids=sorted(
                {c for c in CASE_ID.findall(reply) if c in seen}
                | {c.case_id for c in calls if c.case_id}
            ),
            latency_ms=round((time.perf_counter() - started) * 1000),
        )


def get_ops_assistant() -> OpsAssistant:
    return OpsAssistant()
