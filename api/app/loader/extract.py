"""Deterministic extraction of comparable attributes from free text (notes, KB bodies).

R2 compares these across sources. Only patterns with a clear label are taken; anything vaguer
is left to the Gemini extraction (A3).
"""

import re

# attribute -> pattern with one group for the value
PATTERNS: dict[str, re.Pattern[str]] = {
    "backup_code": re.compile(r"(?i)(?:key ?box|backup key)[^\n]*?\bcode\s*:?\s*\**(\d{4,8})\b"),
    "wifi_ssid": re.compile(r"(?i)\b(?:WLAN|wifi|ssid|network)\s*(?:name)?\s*:\s*\**([\w.-]{3,})"),
    "door_code": re.compile(r"(?i)\bbuilding door\b[^\n]*?\bcode\b[^\n\d]{0,20}(\d{4,8}#?)"),
}

_WINDOW = re.compile(r"(\d{1,2}):(\d{2})\s*(?:to|-|\u2013)\s*(\d{1,2}):(\d{2})")


def comparable_attributes(text: str | None) -> dict[str, str]:
    if not text:
        return {}
    out: dict[str, str] = {}
    for attribute, pattern in PATTERNS.items():
        match = pattern.search(text)
        if match:
            out[attribute] = match.group(1)
    return out


def night_window(text: str | None) -> tuple[str, str] | None:
    """('HH:MM', 'HH:MM') of a time window that wraps past midnight (a night shift), if any."""
    for m in _WINDOW.finditer(text or ""):
        start, end = (int(m.group(1)), int(m.group(2))), (int(m.group(3)), int(m.group(4)))
        if start > end:
            return f"{start[0]:02d}:{start[1]:02d}", f"{end[0]:02d}:{end[1]:02d}"
    return None
