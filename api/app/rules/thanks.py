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
    """Recorded message_claims answer when there is one, else keywords."""
    # No live Gemini here: the rule pass holds the clock lock, so a slow model blocks /radar.
    from app.extract.gemini import GeminiUnavailable, load_recorded

    try:
        return bool(load_recorded(f"message_claims/{message_id}").get("is_thanks"))
    except (GeminiUnavailable, ValueError):
        return keyword_thanks(text)
