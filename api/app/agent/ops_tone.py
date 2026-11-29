"""Tone guard: decide serious vs light in code before the LLM call, strip humour after it."""

import re
from collections.abc import Iterable

from app.contracts import Tone

SERIOUS_TOPICS = re.compile(
    r"(?i)\b(gas|smoke|fire|flood\w*|carbon monoxide|injur\w*|hurt|hospital|ambulance|emergency|"
    r"unsafe|safety|danger\w*|child\w*|kids?|baby|babies|toddler|infant|pregnan\w*|elderly|"
    r"wheelchair|disab\w*|medic\w*|allerg\w*|asthma|health|sick|ill|"
    r"refund|compensat\w*|chargeback|dispute\w*|deposit|invoice|payment|money|lawyer|legal|police)\b"
)
STRESS = re.compile(
    r"(?i)(\burgent\b|\basap\b|panic|stress\w*|furious|angry|\bhelp\b|emergency|hurry|right now|"
    r"!{2,}|\bnow!|damn|shit|fuck)"
)
HUMOUR = re.compile(
    r"(?i)(haha\w*|hehe\w*|\blol\b|\blmao\b|\brofl\b|just kidding|\bjk\b|pun intended|"
    r"\bjoke\w*|\bpun\b|funny|chill out)"
)
EMOJI = re.compile("[\U0001f300-\U0001faff☀-➿\U0001f000-\U0001f2ff️‍]")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
HIGH = ("urgent", "high")


def decide_tone(user_text: str, cases: Iterable[tuple[str, str]]) -> Tone:
    """cases: (priority, text) of every case referenced so far in this conversation."""
    if SERIOUS_TOPICS.search(user_text) or STRESS.search(user_text):
        return "serious"
    for priority, text in cases:
        if priority in HIGH or SERIOUS_TOPICS.search(text):
            return "serious"
    return "light"


def enforce_tone(text: str, tone: Tone) -> str:
    if tone != "serious":
        return text
    kept = [s for s in _SENTENCE.split(text) if not HUMOUR.search(s)]
    return re.sub(r"\s{2,}", " ", EMOJI.sub("", " ".join(kept))).strip()
