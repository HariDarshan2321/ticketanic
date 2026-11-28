"""Async Gemini wrapper (Interactions API): structured output, streaming, recorded fallbacks."""

import asyncio
import json
import logging
import re
import time
from collections.abc import AsyncIterator
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Any

from google import genai
from google.genai import _interactions, types
from pydantic import BaseModel, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.settings import API_DIR, REPO_DIR, get_settings

log = logging.getLogger(__name__)

FALLBACK_DIR = Path(__file__).parent / "fallbacks"
DEFAULT_KEY = "_default"
_KEY_SEGMENT = re.compile(r"^[A-Za-z0-9_.-]+$")
# 429 is left out on purpose: on a hackathon key it means the spend cap, and retrying burns quota.
_RETRY_STATUS = [408, 500, 502, 503, 504]


class GeminiMode(StrEnum):
    LIVE = "live"
    FALLBACK = "fallback"
    MOCK = "mock"


class GeminiSettings(BaseSettings):
    """GEMINI_* knobs not in app.settings; key and primary model come from app.settings."""

    model_config = SettingsConfigDict(
        env_prefix="GEMINI_",
        env_file=(REPO_DIR / ".env", API_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    fallback_model: str = "gemini-3.8-flash"
    # Live replies trade some quality for time to first token; empty = primary model.
    stream_model: str = "gemini-4-hydrogen"
    # Lowest level Gemini 4 accepts (low/medium/high/xhigh); "minimal" is refused.
    stream_thinking_level: str = "low"
    fallback: bool = False
    mock: bool = False
    record: bool = False
    use_cache: bool = True
    timeout_s: float = 20.0
    attempts: int = 3
    initial_delay_s: float = 1.0
    max_delay_s: float = 8.0


class GeminiUnavailable(RuntimeError):
    """No live answer and no recorded response for this key."""


class GeminiQuotaExceeded(GeminiUnavailable):
    """429 from Gemini."""


def _fallback_path(key: str) -> Path:
    segments = key.split("/")
    if not all(_KEY_SEGMENT.match(s) and s not in {".", ".."} for s in segments):
        raise ValueError(f"invalid fallback key {key!r}")
    return FALLBACK_DIR.joinpath(*segments).with_suffix(".json")


def load_recorded(key: str, *, allow_default: bool = False) -> dict[str, Any]:
    path = _fallback_path(key)
    if not path.exists() and allow_default:
        path = _fallback_path(f"{key.split('/')[0]}/{DEFAULT_KEY}")
    if not path.exists():
        raise GeminiUnavailable(f"no recorded Gemini response for {key!r}")
    return json.loads(path.read_text())


def _record(key: str, data: dict[str, Any]) -> None:
    path = _fallback_path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _quota_error() -> GeminiQuotaExceeded:
    return GeminiQuotaExceeded(
        "Gemini returned 429 RESOURCE_EXHAUSTED: the project spend cap or rate limit is "
        "reached. Raise the cap in Google AI Studio or set GEMINI_FALLBACK=1."
    )


def _log_usage(key: str, model: str, started: float, usage: Any) -> None:
    log.info(
        "gemini key=%s model=%s latency_ms=%d input_tokens=%s output_tokens=%s thought_tokens=%s",
        key,
        model,
        (time.monotonic() - started) * 1000,
        getattr(usage, "total_input_tokens", None),
        getattr(usage, "total_output_tokens", None),
        getattr(usage, "total_thought_tokens", None),
    )


class GeminiClient:
    def __init__(self, settings: GeminiSettings | None = None) -> None:
        self.settings = settings or GeminiSettings()
        self._client: genai.Client | None = None

    @property
    def mode(self) -> GeminiMode:
        app = get_settings()
        if self.settings.fallback or app.fallback:
            return GeminiMode.FALLBACK
        if self.settings.mock or not app.gemini_api_key.get_secret_value():
            return GeminiMode.MOCK
        return GeminiMode.LIVE

    @property
    def models(self) -> list[str]:
        primary = get_settings().gemini_model
        return list(dict.fromkeys([primary, self.settings.fallback_model or primary]))

    def _sdk(self) -> genai.Client:
        if self._client is None:
            s = self.settings
            self._client = genai.Client(
                api_key=get_settings().gemini_api_key.get_secret_value(),
                http_options=types.HttpOptions(
                    timeout=int(s.timeout_s * 1000),
                    retry_options=types.HttpRetryOptions(
                        attempts=s.attempts,
                        initial_delay=s.initial_delay_s,
                        max_delay=s.max_delay_s,
                        http_status_codes=_RETRY_STATUS,
                    ),
                ),
            )
        return self._client

    def _recorded(self, key: str) -> dict[str, Any]:
        return load_recorded(key, allow_default=self.mode is GeminiMode.MOCK)

    async def _generate_once(
        self, model: str, prompt: str, request: dict[str, Any], key: str
    ) -> str:
        started = time.monotonic()
        async with asyncio.timeout(self.settings.timeout_s * self.settings.attempts):
            interaction = await self._sdk().aio.interactions.create(
                model=model, input=prompt, store=False, **request
            )
        _log_usage(key, model, started, getattr(interaction, "usage", None))
        return getattr(interaction, "output_text", None) or ""

    async def generate[T: BaseModel](
        self,
        prompt: str,
        schema: type[T],
        *,
        key: str,
        system: str | None = None,
        cached: bool = False,
    ) -> T:
        """Structured output parsed into `schema`; `key` names the recorded response.

        `cached=True` (data-pack extraction) reuses a committed recording even when live.
        """
        if self.mode is not GeminiMode.LIVE:
            return schema.model_validate(self._recorded(key))
        if cached and self.settings.use_cache and _fallback_path(key).exists():
            return schema.model_validate(load_recorded(key))
        request: dict[str, Any] = {
            "response_format": {
                "type": "text",
                "mime_type": "application/json",
                "schema": schema.model_json_schema(),
            },
            "generation_config": {"temperature": 0},
        }
        if system:
            request["system_instruction"] = system
        last_error: Exception | None = None
        # One try per model: the SDK already backs off on 5xx; then switch to the fallback model.
        for model in self.models:
            try:
                parsed = schema.model_validate_json(
                    await self._generate_once(model, prompt, request, key)
                )
            except _interactions.APIError as exc:
                if getattr(exc, "status_code", None) == 429:
                    raise _quota_error() from exc
                last_error = exc
            except (ValidationError, TimeoutError) as exc:
                last_error = exc
            else:
                if self.settings.record:
                    _record(key, parsed.model_dump(mode="json"))
                return parsed
            log.warning("gemini key=%s model=%s failed: %s", key, model, type(last_error).__name__)
        try:
            return schema.model_validate(load_recorded(key))
        except GeminiUnavailable:
            raise GeminiUnavailable(f"Gemini failed for {key!r}: {last_error}") from last_error

    async def stream_text(
        self, prompt: str, *, key: str, system: str | None = None
    ) -> AsyncIterator[str]:
        """Text chunks as they arrive; recorded text is replayed word by word."""
        if self.mode is not GeminiMode.LIVE:
            for word in re.findall(r"\S+\s*", self._recorded(key)["text"]):
                yield word
            return
        model = self.settings.stream_model or self.models[0]
        request: dict[str, Any] = {
            "generation_config": {"thinking_level": self.settings.stream_thinking_level}
        }
        if system:
            request["system_instruction"] = system
        chunks: list[str] = []
        usage: Any = None
        started = time.monotonic()
        try:
            # Only the connect is bounded here; slow consumers (TTS) must not trip the timeout.
            async with asyncio.timeout(self.settings.timeout_s):
                stream = await self._sdk().aio.interactions.create(
                    model=model, input=prompt, stream=True, store=False, **request
                )
        except _interactions.APIError as exc:
            if getattr(exc, "status_code", None) == 429:
                raise _quota_error() from exc
            raise
        async for event in stream:
            kind = getattr(event, "event_type", None)
            if kind == "step.delta":
                delta = event.delta
                if getattr(delta, "type", None) == "text" and delta.text:
                    chunks.append(delta.text)
                    yield delta.text
            elif kind == "interaction.completed":
                usage = getattr(event.interaction, "usage", None) or usage
            elif kind == "error":
                message = getattr(getattr(event, "error", None), "message", None)
                raise GeminiUnavailable(f"Gemini stream error for {key!r}: {message}")
        _log_usage(key, model, started, usage)
        if self.settings.record:
            _record(key, {"text": "".join(chunks)})


@lru_cache
def get_gemini() -> GeminiClient:
    return GeminiClient()
