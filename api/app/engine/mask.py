"""Door and keybox codes never leave the API in clear text (E11)."""

import re
from typing import Any

# No leading \b on purpose: German compounds ("Türcode") must match too.
_KEYWORD = re.compile(r"(?i)(code|\bpin\b|passw|kennwort)")
_DIGITS = re.compile(r"\d{4,8}#?")
_WINDOW = 60  # chars after the keyword, same line; years in that window get masked too
_SECRET_KEYS = {"code", "defaultcode", "password", "pin"}
MASK = "••••"


def mask_text(text: str) -> str:
    spans: list[tuple[int, int]] = []
    for kw in _KEYWORD.finditer(text):
        end = text.find("\n", kw.end())
        stop = min(kw.end() + _WINDOW, len(text) if end == -1 else end)
        spans += [m.span() for m in _DIGITS.finditer(text, kw.end(), stop)]
    if not spans:
        return text
    out, pos = [], 0
    for start, end in sorted(set(spans)):
        if start >= pos:
            out += [text[pos:start], MASK]
            pos = end
    return "".join([*out, text[pos:]])


def mask_record(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: (MASK if k.lower() in _SECRET_KEYS and v else mask_record(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [mask_record(v) for v in value]
    if isinstance(value, str):
        return mask_text(value)
    return value
