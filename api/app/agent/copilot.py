"""Copilot, Assist mode: live tips for the human on the call, from the growing transcript."""

import asyncio
import logging
import re
from collections.abc import Callable
from datetime import datetime

from app.agent import lookups
from app.agent.context import AgentContext, ContextProvider
from app.agent.guest import check_sentence, guest_asks_for_human_decision
from app.agent.llm import LLMRequest, LLMStream, Turn
from app.contracts import Case, Evidence, LiveTip
from app.contracts.common import BERLIN

log = logging.getLogger(__name__)

LLM_TIMEOUT_S = 3.0
SPLIT = "|||"

TOPICS: dict[str, re.Pattern[str]] = {
    "heating": re.compile(
        r"(?i)\b(cold|colder|heating|heater|freezing|boiler|kalt|heizung|therme|froid|chauffage|"
        r"frío|calefacción|frio|aquecimento)"
    ),
    "access": re.compile(
        r"(?i)\b(locked out|door|keypad|key|lock|can't get in|tür|schlüssel|schloss|porte|clé|"
        r"puerta|llave|porta|chave)"
    ),
    "wifi": re.compile(r"(?i)\b(wi-?fi|internet|wlan|router|network)"),
    "child": re.compile(
        r"(?i)\b(child|kid|baby|son|daughter|toddler|kind|sohn|tochter|enfant|bébé|niño|niña|"
        r"hijo|hija|bebé|criança|filho|filha)"
    ),
}

NEXT_SENTENCE: dict[str, dict[str, str]] = {
    "heating": {
        "en": "I understand it is cold. Our technician is being booked now; I will tell you the "
        "time as soon as it is confirmed.",
        "de": "Ich verstehe, dass es kalt ist. Wir buchen gerade den Techniker; ich sage Ihnen "
        "die Uhrzeit, sobald sie bestätigt ist.",
        "fr": "Je comprends qu'il fait froid. Nous réservons le technicien; je vous donne l'heure "
        "dès qu'elle est confirmée.",
        "es": "Entiendo que hace frío. Estamos reservando al técnico; le digo la hora en cuanto "
        "esté confirmada.",
        "pt": "Compreendo que está frio. Estamos a marcar o técnico; digo-lhe a hora assim que "
        "estiver confirmada.",
        "it": "Capisco che fa freddo. Stiamo prenotando il tecnico; le dico l'orario appena "
        "confermato.",
    },
    "access": {
        "en": "I am sending you the access details by secure message right now.",
        "de": "Ich schicke Ihnen die Zugangsdaten jetzt per sicherer Nachricht.",
        "fr": "Je vous envoie les informations d'accès par message sécurisé tout de suite.",
        "es": "Le envío ahora los datos de acceso por mensaje seguro.",
        "pt": "Vou enviar-lhe agora os dados de acesso por mensagem segura.",
        "it": "Le invio adesso i dati di accesso con un messaggio sicuro.",
    },
    "wifi": {
        "en": "Let us check the router together. Can you see it from where you are?",
        "de": "Lassen Sie uns den Router gemeinsam prüfen. Sehen Sie ihn von dort aus?",
        "fr": "Vérifions le routeur ensemble. Le voyez-vous d'où vous êtes?",
        "es": "Revisemos el router juntos. ¿Lo ve desde donde está?",
        "pt": "Vamos verificar o router juntos. Consegue vê-lo daí?",
        "it": "Controlliamo insieme il router. Riesce a vederlo da lì?",
    },
    "decision": {
        "en": "I understand. I am checking this with my colleague and call you back within "
        "15 minutes.",
        "de": "Ich verstehe. Ich kläre das mit meiner Kollegin und rufe Sie in 15 Minuten zurück.",
        "fr": "Je comprends. Je vérifie avec ma collègue et je vous rappelle dans 15 minutes.",
        "es": "Entiendo. Lo consulto con mi compañera y le llamo en 15 minutos.",
        "pt": "Compreendo. Vou confirmar com a minha colega e ligo-lhe dentro de 15 minutos.",
        "it": "Capisco. Verifico con la mia collega e la richiamo entro 15 minuti.",
    },
    "generic": {
        "en": "Thank you, I have noted this. Let me check your booking.",
        "de": "Danke, ich habe das notiert. Ich schaue mir Ihre Buchung an.",
        "fr": "Merci, je l'ai noté. Je regarde votre réservation.",
        "es": "Gracias, lo he anotado. Voy a revisar su reserva.",
        "pt": "Obrigado, anotei. Vou verificar a sua reserva.",
        "it": "Grazie, ho annotato. Controllo la sua prenotazione.",
    },
}


def detect_topics(transcript: str) -> list[str]:
    topics = [name for name, pattern in TOPICS.items() if pattern.search(transcript)]
    if guest_asks_for_human_decision(transcript):
        topics.append("decision")
    return topics


class Copilot:
    def __init__(
        self,
        reservation_id: str,
        provider: ContextProvider,
        agent_language: str = "de",
        llm: LLMStream | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(BERLIN),
    ) -> None:
        self._now = now
        self.reservation_id = reservation_id
        self.provider = provider
        self.agent_language = agent_language
        self.llm = llm
        self._context: asyncio.Task[AgentContext] | None = None

    def prefetch(self) -> asyncio.Task[AgentContext]:
        if self._context is None:
            self._context = asyncio.create_task(self.provider.load(self.reservation_id))
        return self._context

    async def tips(self, transcript: str, guest_language: str | None = None) -> list[LiveTip]:
        ctx = await self.prefetch()
        lang = guest_language or ctx.language
        topics = detect_topics(transcript)
        now = self._now()
        case = _matching_case(ctx, topics)
        on_call = lookups.on_call_tip(topics, now)
        hotel = await lookups.hotel_tip(ctx, now) if lookups.wants_hotel(transcript) else None
        tips = [
            *_facts(ctx, topics, now),
            *_warnings(topics, transcript, now),
            *([_card_tip(case, now)] if case else []),
            *_lookups(ctx, case, topics, now),
            *[t for t in (on_call, hotel) if t],
            await self._next_sentence(ctx, transcript, topics, lang, now),
        ]
        return tips

    async def _next_sentence(
        self, ctx: AgentContext, transcript: str, topics: list[str], lang: str, now: datetime
    ) -> LiveTip:
        key = next((t for t in ("decision", "heating", "access", "wifi") if t in topics), "generic")
        guest_line, agent_line = _template(key, lang), _template(key, self.agent_language)
        if self.llm is not None:
            drafted = await self._draft(ctx, transcript, lang)
            if drafted:
                guest_line, agent_line = drafted
        translation = None if lang == self.agent_language else agent_line
        return LiveTip(kind="next_sentence", text=guest_line, translation=translation, ts=now)

    async def _draft(self, ctx: AgentContext, transcript: str, lang: str) -> tuple[str, str] | None:
        llm = self.llm
        if llm is None:
            return None
        system = (
            "Suggest the next sentence a support agent should say to the guest. Return it in "
            f"language '{lang}', then '{SPLIT}', then the same sentence in "
            f"'{self.agent_language}'. No codes, money or times not in the case data."
        )
        request = LLMRequest(system=system, history=[Turn("guest", transcript)], context=ctx)
        try:
            async with asyncio.timeout(LLM_TIMEOUT_S):
                text = "".join([chunk async for chunk in llm.stream(request)])
        except Exception as exc:  # copilot falls back to templates, never blocks the call
            log.warning("copilot LLM failed: %s", exc)
            return None
        guest_line, _, agent_line = (part.strip() for part in text.partition(SPLIT))
        if not guest_line or not agent_line:
            return None
        if any(check_sentence(s, ctx).flags for s in (guest_line, agent_line)):
            return None
        return guest_line, agent_line


def _template(key: str, lang: str) -> str:
    lines = NEXT_SENTENCE[key]
    return lines.get(lang, lines["en"])


def _matching_case(ctx: AgentContext, topics: list[str]) -> Case | None:
    for topic in topics:
        pattern = TOPICS.get(topic)
        hit = pattern and next(
            (c for c in ctx.cases if pattern.search(f"{c.title} {c.next_step or ''}")), None
        )
        if hit:
            return hit
    return ctx.main_case


def _facts(ctx: AgentContext, topics: list[str], now: datetime) -> list[LiveTip]:
    tips: list[LiveTip] = []
    labels = {"heating": "cold / no heating", "access": "cannot get in", "wifi": "internet"}
    for topic in topics:
        if label := labels.get(topic):
            tips.append(LiveTip(kind="fact", text=f"Guest says: {label} (claim)", ts=now))
    children = "children=" in ctx.unit_facts.get("guests", "") or "child" in topics
    if children and "heating" in topics:
        tips.append(LiveTip(kind="fact", text="Child in the flat + no heating: urgent", ts=now))
    return tips


def _warnings(topics: list[str], transcript: str, now: datetime) -> list[LiveTip]:
    tips: list[LiveTip] = []
    if "decision" in topics:
        tips.append(
            LiveTip(kind="warning", text="Hotel, move or money: a lead must approve", ts=now)
        )
    if re.search(r"(?i)\b(code|pin|keybox)", transcript):
        tips.append(
            LiveTip(
                kind="warning", text="Never read codes on the phone; send them by message", ts=now
            )
        )
    return tips


def _card_tip(case: Case, now: datetime) -> LiveTip:
    card = case.card_id or "no card yet"
    text = f"{case.title} [{card}] - next: {case.next_step or 'see steps'}"
    return LiveTip(kind="card", text=text, evidence=case.evidence[:2], ts=now)


def _lookups(
    ctx: AgentContext, case: Case | None, topics: list[str], now: datetime
) -> list[LiveTip]:
    patterns = [TOPICS[t] for t in topics if t in TOPICS]
    tips: list[LiveTip] = []
    for ev in case.evidence if case else []:
        if any(p.search(ev.label) for p in patterns) or re.search(r"(?i)same|again", ev.label):
            tips.append(LiveTip(kind="lookup", text=ev.label, evidence=[ev], ts=now))
    for kb in ctx.kb:
        if any(p.search(f"{kb.title} {kb.body}") for p in patterns):
            ref = Evidence(label=kb.title, source_file="knowledge.json", source_id=kb.entry_id)
            tips.append(LiveTip(kind="lookup", text=f"KB: {kb.title}", evidence=[ref], ts=now))
    return tips
