"""Staff-side English translation of a guest message; None when English or Gemini is unavailable."""

import asyncio
import logging
import re
from functools import lru_cache

from pydantic import BaseModel, Field

from app.extract.gemini import GeminiClient, GeminiMode, GeminiSettings, load_recorded

log = logging.getLogger(__name__)

TIMEOUT_S = 5
_ENGLISH = {"the", "is", "are", "and", "you", "to", "of", "in", "it", "my", "we", "not", "can"}
_OTHER = {"der", "die", "das", "und", "ist", "nicht", "ich", "wir", "el", "la", "es", "le", "que"}
_SYSTEM = "You translate guest messages for a short-term rental team. Output only the schema."


class Translation(BaseModel):
    language: str = Field(description="Source language name in English, e.g. German.")
    english: str


def looks_english(text: str) -> bool:
    words = re.findall(r"[a-z']+", text.lower())
    if not text.isascii():
        return False
    return sum(w in _ENGLISH for w in words) >= sum(w in _OTHER for w in words) and (
        len(words) < 3 or any(w in _ENGLISH for w in words)
    )


async def _live(client: GeminiClient, text: str, key: str) -> Translation:
    prompt = f"Detect the language and translate into English.\n\n{text}"
    return await client.generate(prompt, Translation, key=key, system=_SYSTEM)


@lru_cache(maxsize=256)
def translate_to_english(text: str, source_id: str) -> Translation | None:
    if not text.strip() or looks_english(text):
        return None
    key = f"translate/{source_id}"
    client = GeminiClient(GeminiSettings(timeout_s=TIMEOUT_S, attempts=1))
    try:
        if client.mode is GeminiMode.LIVE:
            return asyncio.run(asyncio.wait_for(_live(client, text, key), TIMEOUT_S * 2))
        # Recorded only: the mock default would show an unrelated translation.
        return Translation.model_validate(load_recorded(key))
    except Exception as exc:
        log.info("translate unavailable: %s", type(exc).__name__)
        return None
