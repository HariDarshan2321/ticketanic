"""Guest agent, Auto mode: answers from the stay's cases and approved KB, guarded in code."""

import asyncio
import json
import logging
import re
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Literal

from app.agent.context import MASK, AgentContext, ContextProvider, KBEntry, mask_secrets
from app.agent.llm import LLMRequest, LLMStream, Turn, default_llm
from app.agent.ops_names import team_name
from app.agent.policy import (
    GOODBYE_LINE,
    HANDOVER_LINE,
    callback_time,
    conflict_reason,
    handover_lines,
    is_filler_question,
    is_goodbye,
    is_question,
)
from app.agent.property_memory import guest_view, relevant, repeat_fix, repeat_line
from app.contracts import Case, CaseEvent, CaseEventType, Event
from app.contracts.cases import Priority
from app.contracts.common import BERLIN
from app.engine.cases import case_id_for, due_at

log = logging.getLogger(__name__)

LLM_TIMEOUT_S = 8.0
ACTOR = "guest_agent"
HANDOVER_MARKER = "HANDOVER:"

# --- Guardrails (run on every sentence before it is spoken or sent) ----------------------------

_CODE_WORDS = (
    r"(code|keybox|key box|key safe|pin|passcode|schlüssel|türcode|zahlencode|"
    r"cadenas|código|codice)"
)
_CODE_CONTEXT = re.compile(rf"(?i){_CODE_WORDS}\W+(?:\w+\W+){{0,4}}?[\d•*]{{3,8}}")
_LONG_NUMBER = re.compile(r"(?<![\d:.,/])\d{4,8}(?![\d:])")
_SPELLED_DIGITS = re.compile(r"\b(?:\d[\s-]){3,7}\d\b")
_YEAR = re.compile(r"^(19|20)\d\d$")
_CURRENCY = re.compile(
    r"(?i)([€$£]\s?\d|\b(eur|usd|chf)\s?\d|"
    r"\d+(?:[.,]\d+)?\s?(€|eur\b|euros?\b|usd\b|dollars?\b|chf\b|pounds?\b|reais\b))"
)
_MONEY_WORDS = re.compile(
    r"(?i)\b(refund\w*|reimburs\w*|compensat\w*|discount\w*|voucher\w*|free nights?|money back|"
    r"erstatt\w*|rückerstatt\w*|entschädig\w*|rabatt\w*|gutschein\w*|gutschrift\w*|"
    r"rembours\w*|dédommag\w*|réduction|reembols\w*|compensaci\w*|descuento\w*|"
    r"desconto\w*|indemniza\w*)"
)
_PROMISE = re.compile(
    r"(?i)\b((i|we) (promise|guarantee)|guaranteed|"
    r"(we|i)(?:'ll| will) (move|relocate|transfer|upgrade|rebook|switch) (you|us)\b|"
    r"versprech\w*|garantier\w*|"
    r"je (vous )?promets|garanti[es]?\b|prometo|prometemos|garantizamos|garantimos)"
)
_ACTION_DONE = re.compile(
    r"(?i)\b(i|we)(?:'ve| have) (booked|scheduled|dispatched|ordered|refunded|rebooked|moved|"
    r"cancell?ed|confirmed|sent|arranged|organi[sz]ed)\b"
)
_UNSAFE = re.compile(
    r"(?i)\b(gas|fuses?|fuse box|wiring|wires?|ladder|climb\w*|circuit breaker|breaker|"
    r"boiler (cover|panel|casing|door)|(electrical|distribution) (panel|box|cabinet)|"
    r"open (up )?the [\w ]{0,20}(cover|panel|casing)|sicherung\w*|kabel\w*|leiter)\b"
)
_TIME = re.compile(r"(?i)\b([01]?\d|2[0-3])\s?(?:[:.h]\s?([0-5]\d)|\s?(am|pm|uhr)\b)")

_GUEST_ASKS_MONEY_MOVE_HOTEL = re.compile(
    r"(?i)\b(hotels?|hôtel\w*|move us|moving us|another (flat|apartment|unit)|relocat\w*|"
    r"umzieh\w*|umzug|andere (wohnung|unterkunft)|déménag\w*|autre (appartement|logement)|"
    r"mudar\w*|cambiar de (piso|apartamento)|outro apartamento|otro apartamento)"
    r"|" + _MONEY_WORDS.pattern.removeprefix("(?i)")
)

Flag = Literal[
    "code",
    "money",
    "promise",
    "action_claim",
    "unsafe",
    "time",
    "open_step",
    "handover_request",
    "low_confidence",
    "conflict",
    "extra_question",
]


@dataclass(frozen=True)
class GuardResult:
    text: str | None
    flags: tuple[Flag, ...] = ()

    @property
    def needs_handover(self) -> bool:
        return "money" in self.flags


def _norm_time(hour: str, minute: str | None, ampm: str | None) -> str:
    h = int(hour)
    if ampm and ampm.lower() == "pm" and h < 12:
        h += 12
    if ampm and ampm.lower() == "am" and h == 12:
        h = 0
    return f"{h:02d}:{int(minute or 0):02d}"


def known_times(ctx: AgentContext) -> set[str]:
    texts = [*ctx.case_texts(), *ctx.unit_facts.values()]
    return {_norm_time(*m.groups()) for t in texts for m in _TIME.finditer(t)}


_WIFI_WORDS = re.compile(r"(?i)\b(wi-?fi|wlan|network|netzwerk|réseau|red|rete|rede)\b")


def _without_wifi_password(sentence: str, ctx: AgentContext) -> str:
    """The unit's wifi password is guest info, not an access code, when said about wifi."""
    password = ctx.unit_facts.get("wifi:password")
    if password and password not in ctx.secrets and _WIFI_WORDS.search(sentence):
        return sentence.replace(password, "")
    return sentence


def _leaks_code(sentence: str, ctx: AgentContext) -> bool:
    sentence = _without_wifi_password(sentence, ctx)
    if any(s and s in sentence for s in ctx.secrets) or MASK[:2] in sentence:
        return True
    if _CODE_CONTEXT.search(sentence) or _SPELLED_DIGITS.search(sentence):
        return True
    grounded = {n for n in _known_numbers(ctx) if n not in ctx.secrets}
    return any(
        not _YEAR.match(m.group(0)) and m.group(0) not in grounded
        for m in _LONG_NUMBER.finditer(sentence)
    )


def _known_numbers(ctx: AgentContext) -> set[str]:
    """Model numbers like 'FRITZ!Box 5590' from approved KB text; codes are excluded by caller."""
    facts = [v for k, v in ctx.unit_facts.items() if k != "wifi:password"]
    texts = [*(k.body for k in ctx.kb), *(k.title for k in ctx.kb), *facts]
    return {
        m.group(0)
        for t in texts
        for m in _LONG_NUMBER.finditer(t)
        if not _CODE_CONTEXT.search(t[max(0, m.start() - 40) : m.end()])
    }


_DONE_CLAIM = re.compile(
    r"(?i)\b((is|are|am|was|were|has|have|had|been)\s+(\w+\s+)?\w+(ing|ed|en)|"
    r"on (its|the|their) way|already|brought|sent|booked)\b"
)
_PENDING_WORDS = re.compile(
    r"(?i)\b(arrang\w*|pending|will|plan\w*|scheduled|organi[sz]\w*|going to|not|yet)\b|n't\b"
)
_STEP_STOP = {"with", "from", "that", "this", "guest", "their", "there", "under", "about"}


def _stems(text: str) -> set[str]:
    words = re.findall(r"[^\W\d_]{4,}", text.lower())
    return {w[:5] for w in words if w not in _STEP_STOP}


def claims_open_step(sentence: str, ctx: AgentContext) -> bool:
    """English only: a done-sounding sentence that matches a step still open in a case."""
    if not _DONE_CLAIM.search(sentence) or _PENDING_WORDS.search(sentence):
        return False
    said = _stems(sentence)
    open_steps = (s for c in ctx.cases for s in c.steps if s.state != "done")
    return any(len(said & _stems(s.text)) >= 2 for s in open_steps)


def claims_unbooked_action(sentence: str, ctx: AgentContext) -> bool:
    """English only: 'we have booked ...' when no done step in a case says so."""
    if not _ACTION_DONE.search(sentence):
        return False
    said = _stems(sentence)
    done = (s for c in ctx.cases for s in c.steps if s.state == "done")
    return not any(len(said & _stems(s.text)) >= 2 for s in done)


def is_unsafe_instruction(sentence: str, ctx: AgentContext) -> bool:
    """Gas, electrical or climbing advice passes only when it restates a KB entry or case step."""
    said = _stems(sentence)
    texts = [*(k.body.lower() for k in ctx.kb), *(t.lower() for t in ctx.case_texts())]
    return any(
        not any(m.group(0).lower() in t and len(said & _stems(t)) >= 3 for t in texts)
        for m in _UNSAFE.finditer(sentence)
    )


def check_sentence(sentence: str, ctx: AgentContext) -> GuardResult:
    flags: list[Flag] = []
    if _leaks_code(sentence, ctx):
        flags.append("code")
    if claims_open_step(sentence, ctx):
        flags.append("open_step")
    if claims_unbooked_action(sentence, ctx):
        flags.append("action_claim")
    if is_unsafe_instruction(sentence, ctx):
        flags.append("unsafe")
    if _CURRENCY.search(sentence) or _MONEY_WORDS.search(sentence):
        flags.append("money")
    if _PROMISE.search(sentence):
        flags.append("promise")
    allowed = known_times(ctx)
    if any(_norm_time(*m.groups()) not in allowed for m in _TIME.finditer(sentence)):
        flags.append("time")
    return GuardResult(None if flags else sentence, tuple(flags))


_STOP_WORDS = {
    "de": "ich nicht und ist das die der wir sie bitte wie hallo danke wohnung schloss kann "
    "funktioniert geht mein",
    "fr": "je nous est pas le la les bonjour merci vous porte appartement une et ne",
    "es": "yo no es el los hola gracias puerta piso una y funciona que por",
    "pt": "eu não é o os olá obrigado obrigada porta uma e funciona que apartamento",
    "it": "il la non è che di grazie ciao buongiorno porta funziona appartamento acqua sono",
    "en": "i the is not and we you please hello hi thanks door lock my it can does what how",
}
_LANGUAGE_WORDS = {lang: frozenset(words.split()) for lang, words in _STOP_WORDS.items()}


def detect_language(text: str) -> str | None:
    """Cheap stop-word vote so fixed lines (handover, no-code) match what the guest wrote."""
    words = set(re.findall(r"[^\W\d_]+", text.lower()))
    scores = {lang: len(words & vocab) for lang, vocab in _LANGUAGE_WORDS.items()}
    best = max(scores, key=lambda lang: scores[lang])
    ranked = sorted(scores.values(), reverse=True)
    return best if ranked[0] >= 2 and ranked[0] > ranked[1] else None


def guest_asks_for_human_decision(text: str) -> bool:
    return bool(_GUEST_ASKS_MONEY_MOVE_HOTEL.search(text))


_MAINTENANCE = re.compile(
    r"(?i)(heat\w*|hot water|cold (water|shower)|boiler|radiator|leak\w*|broken|"
    r"not working|power|electric\w*|lock\w*|door|wifi|wi-fi|internet|"
    r"heizung|warmwasser|kaputt|defekt|chauffage|calefacción|riscaldamento|rotto)"
)
NEW_CASE_RULE = "GUEST"
REPEAT_TEAM = "property_management_de"


def classify_owner(text: str, danger: bool = False) -> tuple[str, Priority]:
    """Owner team and priority for a problem the guest reports that no rule has seen."""
    if _MAINTENANCE.search(text):
        return "property_management_de", "urgent" if danger else "high"
    return "guest_comm_de_at", "urgent" if danger else "medium"


NO_CODE_LINE = {
    "en": "For safety I cannot say access codes here; a colleague sends them to you securely.",
    "de": "Aus Sicherheitsgründen nenne ich hier keine Codes; eine Kollegin schickt sie sicher.",
    "fr": "Par sécurité je ne donne pas de code ici; une collègue vous l'envoie en toute sécurité.",
    "es": "Por seguridad no puedo decir códigos aquí; una compañera se los envía de forma segura.",
    "pt": "Por segurança não posso dizer códigos aqui; uma colega envia-os de forma segura.",
    "it": "Per sicurezza non posso dire codici qui; una collega glieli invia in modo sicuro.",
}


# --- Agent ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class AgentSentence:
    text: str


@dataclass(frozen=True)
class TurnResult:
    reply: str
    handover: bool
    reason: str | None
    case_id: str | None
    flags: list[str]
    summary: str | None = None
    end_call: bool = False
    callback_by: str | None = None


AgentOutput = AgentSentence | TurnResult


@dataclass
class _TurnState:
    spoken: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    handover_reason: str | None = None
    questions: int = 0
    end_call: bool = False

    def flag(self, *flags: str) -> None:
        self.flags += [f for f in flags if f not in self.flags]


class GuestAgent:
    def __init__(
        self,
        reservation_id: str,
        provider: ContextProvider,
        llm: LLMStream | None = None,
        channel: str = "voice",
        language: str | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.clock = clock or (lambda: datetime.now(BERLIN))
        self.questions_asked = 0
        self.guest_texts: list[str] = []
        self.reservation_id = reservation_id
        self.provider = provider
        self.llm = llm or default_llm()
        self.channel = channel
        self.language = language
        self.conversation_id = f"{channel}-{reservation_id}-{uuid.uuid4().hex[:8]}"
        self.history: list[Turn] = []
        self._context: asyncio.Task[AgentContext] | None = None
        self._spoken_language: str | None = None
        self._new_case_due: datetime = self.clock()

    def prefetch(self) -> asyncio.Task[AgentContext]:
        """Start loading cases + KB on the first partial words; idempotent within a turn."""
        if self._context is None:
            self._context = asyncio.create_task(self.provider.load(self.reservation_id))
        return self._context

    async def context(self) -> AgentContext:
        return await self.prefetch()

    def lang(self, ctx: AgentContext) -> str:
        lang = self.language or self._spoken_language or ctx.language
        return lang if lang in HANDOVER_LINE else "en"

    # Tools the agent (and later Gemini function calling) may use.
    async def get_case(self, case_id: str) -> Case | None:
        return (await self.context()).case(case_id)

    async def get_kb(self, scope_id: str | None = None) -> list[KBEntry]:
        kb = (await self.context()).kb
        return [k for k in kb if scope_id in (None, k.scope_id)]

    async def add_case_event(
        self, case_id: str, type: CaseEventType, data: dict[str, Any]
    ) -> CaseEvent:
        return await self.provider.add_case_event(case_id, type, data, ACTOR)

    async def log_report(self, ctx: AgentContext, text: str) -> None:
        await self._log(ctx, "guest_msg", "guest", text, claim=True)

    async def request_handover(self, reason: str, summary: str) -> None:
        ctx = await self.context()
        if case := ctx.main_case:
            await self.add_case_event(
                case.case_id, "escalated", {"reason": reason, "summary": summary, "to": "staff"}
            )

    async def open_guest_case(
        self,
        ctx: AgentContext,
        guest_text: str,
        reason: str,
        danger: bool = False,
        photo_ids: tuple[str, ...] = (),
        repeat: dict[str, str] | None = None,
    ) -> str:
        """No case covers what the guest reports: open one with their words as evidence."""
        now = self.clock()
        team, priority = classify_owner(guest_text, danger)
        if repeat:
            team, priority = REPEAT_TEAM, "urgent" if danger else "high"
        case_id = case_id_for(NEW_CASE_RULE, [self.reservation_id, self.conversation_id])
        words = mask_secrets(guest_text, ctx.secrets)
        await self.add_case_event(
            case_id,
            "opened",
            {
                "rule": NEW_CASE_RULE,
                "title": f"{ctx.guest_name or 'Guest'} reports: {words[:120]}",
                "lane": "above",
                "scope": "reservation",
                "scope_ids": [self.reservation_id],
                "unit_id": ctx.unit_id,
                "building_id": ctx.building_id,
                "card_id": None,
                "steps": [
                    {"id": "s1", "text": "Call the guest back", "owner": None, "state": "todo"}
                ],
                "evidence": [
                    {
                        "label": f"Guest said: {words}",
                        "source_file": "conversations.json",
                        "source_id": self.conversation_id,
                    },
                    *(
                        {"label": "Guest photo", "source_file": "guest_photos", "source_id": p}
                        for p in photo_ids
                    ),
                    *([repeat] if repeat else []),
                ],
                "reason": reason,
            },
        )
        await self.add_case_event(case_id, "assigned", {"team": team, "person": None})
        due = due_at(priority, now)
        await self.add_case_event(
            case_id,
            "prioritised",
            {
                "priority": priority,
                "due_at": due.isoformat(),
                "why": "guest reports danger" if danger else "guest report",
            },
        )
        self._new_case_due = due
        return case_id

    async def turn(self, text: str) -> AsyncIterator[AgentOutput]:
        """One guest turn: yields guarded sentences as they are ready, then a TurnResult."""
        ctx = await self.context()
        # Reload next turn so approved KB fixes and new case steps reach the guest.
        self._context = None
        self._spoken_language = detect_language(text) or self._spoken_language
        await self._log(ctx, "guest_msg", "guest", text, claim=True)
        replied = self._case_told()
        earlier, self.guest_texts = self.guest_texts, [*self.guest_texts, text]
        self.history.append(Turn("guest", text))
        lang = self.lang(ctx)
        state = _TurnState()
        repeat_evidence: dict[str, str] | None = None

        if guest_asks_for_human_decision(text):
            state.flag("handover_request")
            state.handover_reason = "guest asks for money, a move or a hotel"
        elif reason := conflict_reason(text, earlier, replied):
            state.flag("conflict")
            state.handover_reason = reason
        elif fix := self._repeat(ctx, text):
            state.flag("repeat_fault")
            state.handover_reason = f"same fault again after the fix of {fix.done_at:%Y-%m-%d}"
            repeat_evidence = {
                "label": f"Fixed before: {fix.title} ({fix.done_at:%Y-%m-%d})",
                "source_file": fix.source_file,
                "source_id": fix.source_id,
            }
            line = repeat_line(lang, fix)
            state.spoken.append(line)
            yield AgentSentence(line)
        elif is_goodbye(text, replied):
            state.end_call = True
            state.spoken.append(GOODBYE_LINE[lang])
            yield AgentSentence(GOODBYE_LINE[lang])
        else:
            async for sentence in self._guarded_stream(ctx, state):
                yield AgentSentence(sentence)
            if not state.spoken and not state.handover_reason:
                state.flag("low_confidence")
                state.handover_reason = "no safe answer"

        new_case_id = None
        callback = None
        if state.handover_reason:
            if ctx.main_case is None:
                new_case_id = await self.open_guest_case(
                    ctx, text, state.handover_reason, repeat=repeat_evidence
                )
                team = REPEAT_TEAM if repeat_evidence else classify_owner(text)[0]
                due = self._new_case_due
            else:
                team, due = ctx.main_case.owner.team, ctx.main_case.due_at
            callback = callback_time(due, self.clock())
            for line in handover_lines(lang, team_name(team), callback):
                state.spoken.append(line)
                yield AgentSentence(line)
            state.end_call = True
        reply = " ".join(state.spoken)
        result = await self._finish(ctx, text, reply, state)
        yield replace(result, case_id=new_case_id or result.case_id, callback_by=callback)

    async def _finish(
        self, ctx: AgentContext, guest_text: str, reply: str, state: _TurnState
    ) -> TurnResult:
        self.history.append(Turn("agent", reply))
        self.questions_asked += state.questions
        await self._log(ctx, "bot_msg", ACTOR, reply)
        case = ctx.main_case
        summary = None
        if state.handover_reason:
            summary = f"Guest said: {guest_text!r}. Reason: {state.handover_reason}."
            await self.request_handover(state.handover_reason, summary)
        elif case:
            await self.add_case_event(
                case.case_id, "guest_told", {"text": reply, "channel": self.channel}
            )
        return TurnResult(
            reply=reply,
            handover=state.handover_reason is not None,
            reason=state.handover_reason,
            case_id=case.case_id if case else None,
            flags=state.flags,
            summary=summary,
            end_call=state.end_call,
        )

    def _repeat(self, ctx: AgentContext, text: str) -> Any:
        """A fault the guest says is back, fixed recently, with no open case covering it."""
        if ctx.main_case is not None:
            return None
        return repeat_fix(ctx.memory, text, self.clock())

    def _case_told(self) -> bool:
        return any(t.role == "agent" for t in self.history)

    async def _guarded_stream(self, ctx: AgentContext, state: _TurnState) -> AsyncIterator[str]:
        request = LLMRequest(
            system=system_prompt(
                ctx,
                self.lang(ctx),
                case_told=self._case_told(),
                guest_text=self.guest_texts[-1] if self.guest_texts else "",
            ),
            history=list(self.history),
            context=ctx,
        )
        lang = self.lang(ctx)
        try:
            async with asyncio.timeout(LLM_TIMEOUT_S):
                async for sentence in sentences(self.llm.stream(request)):
                    if sentence.startswith(HANDOVER_MARKER):
                        state.flag("low_confidence")
                        state.handover_reason = sentence.removeprefix(HANDOVER_MARKER).strip()
                        return
                    if is_question(sentence):
                        if is_filler_question(sentence) or self.questions_asked + state.questions:
                            state.flag("extra_question")
                            continue
                        state.questions += 1
                    result = check_sentence(sentence, ctx)
                    state.flag(*result.flags)
                    if result.needs_handover:
                        state.handover_reason = "answer touched money"
                        return
                    if "code" in result.flags and NO_CODE_LINE[lang] not in state.spoken:
                        state.spoken.append(NO_CODE_LINE[lang])
                        yield NO_CODE_LINE[lang]
                    if result.text:
                        state.spoken.append(result.text)
                        yield result.text
        except Exception as exc:  # LLM down or slow: hand over instead of going silent.
            log.warning("guest agent LLM failed: %s", type(exc).__name__)
            state.flag("low_confidence")
            state.handover_reason = "agent unavailable"

    async def _log(
        self,
        ctx: AgentContext,
        kind: Literal["guest_msg", "bot_msg"],
        actor: str,
        text: str,
        claim: bool = False,
    ) -> None:
        payload: dict[str, Any] = {"text": text, "channel": self.channel}
        if claim:
            payload["claim"] = True
        await self.provider.log_event(
            Event(
                ts=datetime.now(BERLIN),
                seq=self.provider.next_seq(),
                kind=kind,
                entity_ids=[i for i in (ctx.reservation_id, ctx.unit_id) if i],
                payload=payload,
                source_file=f"live:{self.channel}",
                source_id=self.conversation_id,
                actor=actor,
            )
        )


_SENTENCE_END = re.compile(r"(.+?[.!?…])\s+", re.S)


async def sentences(tokens: AsyncIterator[str]) -> AsyncIterator[str]:
    """Re-chunk a token stream into whole sentences (split only before whitespace)."""
    buffer = ""
    async for token in tokens:
        buffer += token
        while match := _SENTENCE_END.match(buffer):
            if sentence := match.group(1).strip():
                yield sentence
            buffer = buffer[match.end() :]
    if tail := buffer.strip():
        yield tail


ONCE_TOLD = (
    " You already told the guest the case status on this call: do not repeat it; answer only "
    "what they ask now, or greet back in one short sentence."
)


def system_prompt(
    ctx: AgentContext,
    reply_language: str | None = None,
    case_told: bool = False,
    guest_text: str = "",
) -> str:
    facts = {
        "guest": ctx.guest_name,
        "language": ctx.language,
        "open_cases": [
            {
                "case_id": c.case_id,
                "title": c.title,
                "next_step": c.next_step,
                "steps": [
                    {"text": s.text, "status": "done" if s.state == "done" else "pending"}
                    for s in c.steps
                ],
                "guest_line": c.guest_line,
            }
            for c in ctx.cases
        ],
        "knowledge": [{"title": k.title, "body": k.body} for k in ctx.kb],
        "unit_facts": ctx.unit_facts,
        "earlier_jobs_same_issue": guest_view(relevant(ctx.memory, guest_text)),
    }
    data = mask_secrets(json.dumps(facts, ensure_ascii=False), ctx.secrets)
    return (
        "You are the voice assistant of an apartment operator, on a live call with a guest. "
        f"Answer in the language the guest wrote in ('{reply_language or ctx.language}'), not "
        "the booking language, in 1-3 short spoken sentences. Use ONLY the data below. "
        "Say what is being done next, from the case. Say a step with status 'pending' as "
        "'we are arranging ...', never as done or under way. You may give the unit's wifi name "
        "and wifi password from unit_facts when the guest asks about wifi. Never say door, "
        "keybox or building codes, money amounts, refunds or promises, and never a time that "
        "is not in the data. "
        "earlier_jobs_same_issue lists past fixes of the same issue in this flat: mention one "
        "only if the guest reports that issue again, with its date and 'by', never a name, "
        "price or phone number; if the list is empty say nothing about earlier jobs. "
        "Give the answer and the next step from the data, then stop: no follow-up questions, "
        "never ask 'anything else'. Ask at most one question in the whole conversation, only if "
        "you cannot act without the answer. "
        f"If the guest wants money, a move or a hotel, or you are unsure, reply exactly "
        f"'{HANDOVER_MARKER} <reason>'.{ONCE_TOLD if case_told else ''}\nDATA: {data}"
    )
