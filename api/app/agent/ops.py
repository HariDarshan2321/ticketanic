"""Ops assistant (Tic): Gemini tool calls with a code-enforced confirm gate."""

import asyncio
import json
import logging
import re
import time
import uuid
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.agent import ops_names
from app.agent.ops_memory import get_memory_store, memory_block, sanitize
from app.agent.ops_tone import decide_tone, enforce_tone
from app.agent.ops_tools import (
    CASE_ID,
    DECLARATIONS,
    READ_TOOLS,
    WRITE_TOOLS,
    OpsTools,
    ToolError,
    ToolOutcome,
    find_case,
    safe_result,
)
from app.agent.ops_ui import compact_citations, derive, guard_markers
from app.contracts import (
    MemoryItem,
    OpsPending,
    OpsToolCall,
    OpsTurnResponse,
    SessionUser,
    Tone,
    UiAction,
)
from app.engine.mask import mask_text
from app.extract.gemini import GeminiMode, GeminiSettings, get_gemini
from app.settings import get_settings

log = logging.getLogger("ticketanic.ops")

MAX_ROUNDS = 4
MAX_CONVERSATIONS = 200
MEMORY_IN_PROMPT = 20
YES = re.compile(r"(?i)^\W*(yes|yeah|yep|ja|confirm(ed)?|do it|go ahead|ok(ay)?|sure)\b")
STOP = re.compile(r"(?i)^\W*(ok(ay)?\W+)?(stop|stopp|halt|wait|warte|enough|be quiet)\W*$")
NO = re.compile(r"(?i)^\W*(no|nope|nein|cancel|stop|don't|do not)\b")
SYSTEM = """You are Tic, Ticketanic's assistant for apartment operations staff.
Warm and brief: one to three sentences, suitable to be spoken.
Use the tools for every fact. Never write ids (c-..., bld-..., unt-...) or team keys in replies:
say the guest or case title, the flat and building name, the city and street address, the team's
display name and the owner's name instead.
If a case has no steps because no card matched, say so plainly; if the tool lists a draft card,
say it needs approval and offer to show it.
Cite facts from tool results as [n], using the "src" numbers in those results; never invent one.
To act (assign, dispatch, escalate, note, close, approve, message all guests in a building),
call the write tool directly;
the system asks the staff member to confirm, so do not ask for confirmation yourself.
Call remember only for lasting preferences the staff member states; never store codes, phone
numbers or guest addresses. Never say door, keybox or wifi codes or passwords. Never promise
money to guests."""
TONE_LINES = {
    "serious": "TONE: SERIOUS. No jokes, no emoji, no banter. Calm and precise.",
    "light": "TONE: LIGHT. At most one short, dry remark, never about a guest or a problem.",
}
Emit = Callable[[str, Any], Awaitable[None]] | None


def build_system(tone: Tone, memory: list[MemoryItem]) -> str:
    return f"{SYSTEM}\n{TONE_LINES[tone]}{memory_block(memory)}"


class OpsLLM(Protocol):
    async def step(
        self, steps: list[dict[str, Any]], system: str = SYSTEM
    ) -> list[dict[str, Any]]: ...


class GeminiOpsLLM:
    """Interactions API with function tools; steps are passed back in full each round."""

    def __init__(self, model: str | None = None) -> None:
        self.client = get_gemini()
        settings = GeminiSettings()
        # Measured: neon ~6.2 s, hydrogen ~2.5 s per tool round trip; voice needs hydrogen.
        self.model = model or settings.stream_model or get_settings().gemini_model
        self.thinking = settings.stream_thinking_level

    async def step(self, steps: list[dict[str, Any]], system: str = SYSTEM) -> list[dict[str, Any]]:
        started = time.monotonic()
        async with asyncio.timeout(self.client.settings.timeout_s):
            interaction = await self.client._sdk().aio.interactions.create(
                model=self.model,
                input=steps,
                tools=[{"type": "function", **d} for d in DECLARATIONS],
                system_instruction=system,
                generation_config={"thinking_level": self.thinking},
                store=False,
            )
        log.info("ops llm model=%s ms=%d", self.model, (time.monotonic() - started) * 1000)
        return [s.model_dump(mode="json", exclude_none=True) for s in interaction.steps or []]


ORDINALS = ("first", "second", "third", "fourth", "fifth")
ORDINAL = re.compile(r"(?i)\b(" + "|".join(ORDINALS) + r"|top)\b")


class ScriptedOpsLLM:
    """Offline planner for CI and keyless demos: keyword intents, then a summary of results."""

    async def step(self, steps: list[dict[str, Any]], system: str = SYSTEM) -> list[dict[str, Any]]:
        last = steps[-1]
        if last.get("type") == "function_result":
            return [_text(_summarise(last))]
        text = _user_text(last).lower()
        if text.startswith("remember"):
            note = text.removeprefix("remember").strip().removeprefix("that").strip()
            return [_call("remember", {"text": note, "kind": "preference"})]
        ids = CASE_ID.findall(text)
        by_position = _ordinal_case(text, steps)
        cid = ids[0] if ids else by_position or _last_case(steps)
        intents = [
            ("dispatch", "dispatch", {"case_id": cid}),
            ("escalate", "escalate", {"case_id": cid}),
            ("close", "close_case", {"case_id": cid, "outcome": "closed"}),
            ("on call", "who_is_on_call", {"team": "property_management"}),
            ("knowledge", "search_kb", {"query": text}),
        ]
        if re.search(r"(?i)\bshow\b.*\b(it|draft)\b|\bdraft\b", text):
            draft = _last_draft(steps)
            if draft:
                return [_call("get_draft_card", {"draft_id": draft})]
        if re.search(r"(?i)clean|repair|maintenance|history", text) and cid:
            kinds = ["cleaning"] if "clean" in text else None
            return [_call("get_unit_history", {"unit_or_case_id": cid, "kinds": kinds})]
        for word, name, args in intents:
            if word in text:
                return [_call(name, args)]
        if ids or by_position:
            return [_call("get_case", {"case_id": cid})]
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


def _last_draft(steps: list[dict[str, Any]]) -> str | None:
    for s in reversed(steps):
        if s.get("type") == "function_result":
            m = re.search(r'"draft_id": "([^"]+)"', str(s.get("result")))
            if m:
                return m.group(1)
    return None


def _ordinal_case(text: str, steps: list[dict[str, Any]]) -> str | None:
    """'the first one' resolves against the last list a tool returned."""
    m = ORDINAL.search(text)
    if not m:
        return None
    word = m.group(1).lower()
    index = ORDINALS.index(word) if word in ORDINALS else 0
    for s in reversed(steps):
        if s.get("type") == "function_result" and s.get("name") == "list_cases":
            try:
                rows = json.loads(s.get("result") or "{}").get("cases") or []
            except ValueError:
                return None
            return rows[index]["case_id"] if index < len(rows) else None
    return None


def _mark(row: dict[str, Any]) -> str:
    return f" [{row['src']}]" if row.get("src") else ""


def _summarise(result: dict[str, Any]) -> str:
    try:
        data = json.loads(result.get("result") or "{}")
    except ValueError:
        return str(result.get("result"))
    if not isinstance(data, dict):
        return str(data)
    if "cases" in data:
        rows = data["cases"][:3]
        listed = "; ".join(f"{c['title']} ({c['priority']}){_mark(c)}" for c in rows)
        return f"{data['count']} open cases. {listed}." if rows else "No open cases match."
    if "jobs" in data:
        return _history_sentence(data)
    if "draft_id" in data and "steps" in data:
        listed = "; ".join(data["steps"][:3])
        return f"Draft card {data['draft_id']}{_mark(data)}, not approved yet. Steps: {listed}."
    if "steps" in data and data.get("no_card"):
        draft = data.get("draft_card")
        offer = (
            f" A draft card exists ({draft['draft_id']}) but needs approval. Want me to show it?"
            if draft
            else ""
        )
        return (
            f"{data['title']}{_mark(data)}. No active card matched"
            f"{', so there are no steps yet' if not data['steps'] else ''}.{offer}"
            + "".join(_mark(e) for e in (data.get("evidence") or [])[:3])
        )
    if "steps" in data:
        owner, nxt = data["owner"], data["next_step"]
        cites = "".join(_mark(e) for e in (data.get("evidence") or [])[:3])
        return f"{data['title']}{_mark(data)}. Owner {owner}. Next: {nxt}.{cites}"
    if "on_call" in data:
        names = ", ".join(p["name"] + _mark(p) for p in data["on_call"]) or "nobody"
        return f"On call: {names}."
    if "saved" in data:
        return "Noted, I will remember that."
    if "entries" in data:
        return (
            f"Found {len(data['entries'])} entries and {len(data['pending_fixes'])} pending fixes."
        )
    return str(data.get("error") or data)


def _history_sentence(data: dict[str, Any]) -> str:
    done = [j for j in data["jobs"] if not j["upcoming"] and j["status"] == "Finished"]
    if not done:
        return data.get("note") or "No past jobs for this unit."
    last = done[-1]
    return (
        f"Last {last['kind']}: {last['what']} on {last['date']} by {last['who'] or 'unknown'}, "
        f"{last['status'].lower()}{_mark(last)}."
    )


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
    user_texts: list[str] = field(default_factory=list)
    summarised: bool = False
    writing: bool = False
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


@dataclass
class TurnState:
    text: str
    emit: Callable[[str, Any], Awaitable[None]] | None = None
    calls: list[OpsToolCall] = field(default_factory=list)
    ui: list[UiAction] = field(default_factory=list)
    tone: Tone = "light"
    memory: list[MemoryItem] = field(default_factory=list)

    async def add_call(self, call: OpsToolCall) -> None:
        self.calls.append(call)
        if self.emit:
            await self.emit("tool", call)

    async def add_ui(self, actions: list[UiAction]) -> None:
        for action in actions:
            self.ui.append(action)
            if self.emit:
                await self.emit("ui_action", action)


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


def _load_memory(user: str) -> list[MemoryItem]:
    try:
        return get_memory_store().list(user, MEMORY_IN_PROMPT)
    except Exception:
        log.exception("ops memory unavailable")
        return []


def summarise_conversation(convo: Conversation) -> str | None:
    """One line saved when a conversation ends; None when nothing was looked at."""
    cases = sorted(c for c in convo.tools.seen if CASE_ID.fullmatch(c))
    if not convo.user_texts or not (cases or len(convo.user_texts) > 1):
        return None
    asked = "; ".join(t[:60] for t in convo.user_texts[:3])
    looked = f" Looked at {', '.join(cases[:5])}." if cases else ""
    return sanitize(f"Asked: {asked}.{looked}")


class OpsAssistant:
    def __init__(self, llm: OpsLLM | None = None) -> None:
        self.llm = llm or default_ops_llm()

    async def turn(
        self,
        convo: Conversation,
        text: str,
        confirm: bool | None = None,
        case_id: str | None = None,
        emit: Emit = None,
    ) -> OpsTurnResponse:
        started = time.perf_counter()
        async with convo.lock:
            tools = convo.tools
            tools.sources.reset()
            tools.risk.clear()
            if case_id:
                tools.seen.add(case_id)
                self._note_page_case(tools, case_id)
            state = TurnState(text.strip(), emit, memory=_load_memory(tools.user.name))
            snapshot = (len(convo.steps), len(convo.user_texts), convo.pending)
            try:
                return await self._turn_locked(convo, state, confirm, started)
            except asyncio.CancelledError:
                if not convo.writing:
                    del convo.steps[snapshot[0] :], convo.user_texts[snapshot[1] :]
                    convo.pending = snapshot[2]
                raise

    async def _turn_locked(
        self, convo: Conversation, state: TurnState, confirm: bool | None, started: float
    ) -> OpsTurnResponse:
        text = state.text
        if STOP.match(text) and not convo.pending:
            return self._response(convo, "Okay.", state, started)
        if convo.pending:
            decision = confirm
            if decision is None and YES.match(text):
                decision = True
            elif decision is None and NO.match(text):
                decision = False
            if decision is not None or not text:
                convo.writing = bool(decision)
                try:
                    reply = await self._decide(convo, bool(decision), state)
                finally:
                    convo.writing = False
                return self._response(convo, reply, state, started)
            self._settle(convo, "Cancelled: the staff member changed the subject.")
        if not text:
            return self._response(convo, "Say or type what you need.", state, started)
        convo.user_texts.append(text)
        convo.steps.append({"type": "user_input", "content": [{"type": "text", "text": text}]})
        reply = await self._plan(convo, state)
        return self._response(convo, reply, state, started)

    @staticmethod
    def _note_page_case(tools: OpsTools, case_id: str) -> None:
        try:
            case = find_case(case_id)
        except ToolError:
            return
        tools.risk[case_id] = (case.priority, f"{case.title} {case.guest_line or ''}")

    def _settle(self, convo: Conversation, result: str) -> None:
        pending = convo.pending
        if pending:
            convo.steps.append(_result_step(pending.call_id, pending.tool, result))
            convo.pending = None

    async def _decide(self, convo: Conversation, yes: bool, state: TurnState) -> str:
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
        await state.add_call(_chip(pending.tool, outcome, write=True))
        if outcome.ok:
            await state.add_ui(derive(pending.tool, pending.args, outcome.result, write=True))
        self._settle(convo, safe_result(outcome.result))
        reply = f"Done. {outcome.label}." if outcome.ok else outcome.label
        convo.steps.append(_text(reply))
        return reply

    def _tone(self, convo: Conversation, state: TurnState) -> Tone:
        return decide_tone(state.text, convo.tools.risk.values())

    async def _plan(self, convo: Conversation, state: TurnState) -> str:
        for _ in range(MAX_ROUNDS):
            state.tone = self._tone(convo, state)
            system = build_system(state.tone, state.memory)
            try:
                out = await self.llm.step(list(convo.steps), system)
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
                await self._run_call(convo, state, call)
            if convo.pending:
                return convo.pending.prompt
        return "That took too many steps. Please ask more specifically."

    async def _run_call(self, convo: Conversation, state: TurnState, call: dict[str, Any]) -> None:
        name, args = call.get("name", ""), call.get("arguments") or {}
        if name in WRITE_TOOLS and convo.pending is None:
            try:
                clean, prompt, cid = convo.tools.plan(name, args)
            except ToolError as exc:
                convo.steps.append(_result_step(call["id"], name, json.dumps({"error": str(exc)})))
                await state.add_call(OpsToolCall(name=name, label=str(exc), ok=False, write=True))  # type: ignore[arg-type]
                return
            convo.pending = PendingWrite(
                call["id"], name, clean, f"{prompt} Say yes to confirm.", cid
            )
            return
        if name in WRITE_TOOLS:
            result = json.dumps({"error": "One action at a time; confirm the first one."})
            convo.steps.append(_result_step(call["id"], name, result))
            return
        outcome = self._read(convo, name, args)
        await state.add_call(_chip(name, outcome))
        if outcome.ok:
            await state.add_ui(derive(name, args, outcome.result))
        convo.steps.append(_result_step(call["id"], name, safe_result(outcome.result)))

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
        self, convo: Conversation, reply: str, state: TurnState, started: float
    ) -> OpsTurnResponse:
        tools = convo.tools
        seen, calls = tools.seen, state.calls
        tone = self._tone(convo, state)
        reply = guard_reply(enforce_tone(reply or "Done.", tone), seen)
        reply = guard_markers(reply, tools.sources.numbers())
        case_ids_in_reply = {c for c in CASE_ID.findall(reply) if c in seen}
        reply, sources = compact_citations(reply, list(tools.sources.items.values()))
        reply = ops_names.humanise_reply(reply) or "Done."
        case_ids_in_reply |= {s.case_id for s in sources if s.kind == "case" and s.case_id}
        pending = convo.pending
        return OpsTurnResponse(
            conversation_id=convo.id,
            reply=reply,
            tool_calls=calls,
            pending=OpsPending(
                tool=pending.tool,
                args=pending.args,
                prompt=ops_names.humanise_reply(guard_reply(pending.prompt, seen)),
                case_id=pending.case_id,
            )  # type: ignore[arg-type]
            if pending
            else None,
            case_ids=sorted(case_ids_in_reply | {c.case_id for c in calls if c.case_id}),
            ui_actions=state.ui,
            sources=sources,
            searched_cases=tools.searched,
            tone=tone,
            latency_ms=round((time.perf_counter() - started) * 1000),
        )

    @staticmethod
    def trim_heard(convo: Conversation, heard: str) -> None:
        """After an interruption keep only the part of the last reply the user heard."""
        text = f"{heard.strip()} (interrupted)".strip()
        for step in reversed(convo.steps):
            if step.get("type") == "model_output":
                step["content"] = [{"type": "text", "text": text}]
                return

    def end(self, convo: Conversation) -> MemoryItem | None:
        """Save a one-line conversation summary to memory, once."""
        if convo.summarised:
            return None
        text = summarise_conversation(convo)
        convo.summarised = True
        if not text:
            return None
        try:
            return get_memory_store().add(convo.tools.user.name, "summary", text, None)
        except Exception:
            log.exception("ops summary not saved")
            return None


def get_ops_assistant() -> OpsAssistant:
    return OpsAssistant()
