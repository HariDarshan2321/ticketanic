"""Small streaming-LLM protocol so the agent does not depend on one client.

The Gemini client (`app.extract.gemini.stream_text`) is plugged in by `default_llm()` when it
exists and a key is set; otherwise a deterministic mock grounded in the case data answers.
"""

import asyncio
import importlib
import re
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Literal, Protocol

from app.agent.context import AgentContext
from app.settings import get_settings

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


StreamText = Callable[..., AsyncIterator[str]]


class GeminiLLM:
    """Adapter for `stream_text(prompt, *, system=...)` from app/extract/gemini.py."""

    def __init__(self, stream_text: StreamText) -> None:
        self._stream_text = stream_text

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        async for chunk in self._stream_text(request.prompt(), system=request.system):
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
    settings = get_settings()
    if settings.fallback or not settings.gemini_api_key.get_secret_value():
        return MockLLM(grounded_reply)
    try:
        module = importlib.import_module("app.extract.gemini")
    except ImportError:
        return MockLLM(grounded_reply)
    stream_text = getattr(module, "stream_text", None)
    return GeminiLLM(stream_text) if stream_text else MockLLM(grounded_reply)


SORRY = {
    "en": "I am sorry about this.",
    "de": "Das tut mir leid.",
    "fr": "Je suis désolé.",
    "es": "Lo siento mucho.",
    "pt": "Lamento muito.",
}
WORKING_ON = {
    "en": "Right now our team is on it: {step}.",
    "de": "Unser Team kümmert sich gerade darum: {step}.",
    "fr": "Notre équipe s'en occupe: {step}.",
    "es": "Nuestro equipo se está ocupando: {step}.",
    "pt": "A nossa equipa está a tratar disso: {step}.",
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
