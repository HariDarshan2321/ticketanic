"""Small streaming-LLM protocol; `default_llm()` picks live Gemini or the grounded offline mock."""

import asyncio
import re
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Literal, Protocol

from app.agent.context import AgentContext
from app.extract.gemini import GeminiClient, GeminiMode, get_gemini

Role = Literal["guest", "agent"]


@dataclass(frozen=True)
class Turn:
    role: Role
    text: str


@dataclass(frozen=True)
class LLMRequest:
    system: str
    history: list[Turn]
    context: AgentContext | None = field(default=None, compare=False)

    def prompt(self) -> str:
        return "\n".join(f"{t.role.upper()}: {t.text}" for t in self.history) + "\nAGENT:"


class LLMStream(Protocol):
    def stream(self, request: LLMRequest) -> AsyncIterator[str]: ...


class GeminiLLM:
    """Adapter onto `GeminiClient.stream_text(prompt, *, key, system)`."""

    def __init__(self, client: GeminiClient, key: str = "agent/live") -> None:
        self._client = client
        self._key = key

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        async for chunk in self._client.stream_text(
            request.prompt(), key=self._key, system=request.system
        ):
            yield chunk


class MockLLM:
    """Streams a scripted reply word by word, like a real token stream."""

    def __init__(self, reply: Callable[[LLMRequest], str], delay_s: float = 0.0) -> None:
        self._reply = reply
        self._delay_s = delay_s

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        for token in re.findall(r"\S+\s*", self._reply(request)):
            if self._delay_s:
                await asyncio.sleep(self._delay_s)
            yield token


def default_llm() -> LLMStream:
    client = get_gemini()
    if client.mode is not GeminiMode.LIVE:
        return MockLLM(grounded_reply)
    return GeminiLLM(client)


SORRY = {
    "en": "I am sorry about this.",
    "de": "Das tut mir leid.",
    "fr": "Je suis désolé.",
    "es": "Lo siento mucho.",
    "pt": "Lamento muito.",
    "it": "Mi dispiace molto.",
}
WORKING_ON = {
    "en": "Right now our team is on it: {step}.",
    "de": "Unser Team kümmert sich gerade darum: {step}.",
    "fr": "Notre équipe s'en occupe: {step}.",
    "es": "Nuestro equipo se está ocupando: {step}.",
    "pt": "A nossa equipa está a tratar disso: {step}.",
    "it": "Il nostro team se ne sta occupando: {step}.",
}


def grounded_reply(request: LLMRequest) -> str:
    """Offline answer: the guest line and the current open step of the main case, nothing else."""
    ctx = request.context
    case = ctx.main_case if ctx else None
    if ctx is None or case is None:
        return "HANDOVER: no open case for this stay"
    lang = ctx.language if ctx.language in SORRY else "en"
    name = f" {ctx.guest_name}," if ctx.guest_name else ""
    parts = [f"Hi{name} {SORRY[lang]}".replace(" ,", ",")]
    if case.guest_line:
        parts.append(case.guest_line)
    step = next((s for s in case.steps if s.state != "done"), None)
    if step:
        parts.append(WORKING_ON[lang].format(step=step.text[0].lower() + step.text[1:]))
    return " ".join(parts)
