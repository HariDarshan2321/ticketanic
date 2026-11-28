"""Is a guest message only thanks, with nothing left to do? (E9 filter)."""

import logging
import re
from functools import lru_cache

log = logging.getLogger(__name__)

_THANKS = re.compile(
    r"(?i)\b(thank|thanks|danke|merci|grazie|gracias|dzięki|super|perfect|great)\b"
)
_OPEN = re.compile(r"(?i)[?¿]|\b(but|aber|problem|not|nicht|kein|no)\b")


def keyword_thanks(text: str) -> bool:
    return len(text) <= 60 and bool(_THANKS.search(text)) and not _OPEN.search(text)


@lru_cache(maxsize=4096)
def is_thanks(message_id: str, text: str) -> bool:
    """Gemini message_claims (A3, recorded fallback) or, when it has no answer, keywords."""
    try:
        from app.engine.extraction import run_extractor
        from app.extract.extractors import message_claims

        result, live = run_extractor(message_claims, text, "guest", "", source_id=message_id)
        if live or result.is_thanks:
            return result.is_thanks
    except Exception:
        log.warning("message_claims failed for %s", message_id, exc_info=True)
    return keyword_thanks(text)
