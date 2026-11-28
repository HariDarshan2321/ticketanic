"""Door and keybox codes never leave the API in clear text (E11)."""

import re
from typing import Any

_CODE_IN_TEXT = re.compile(r"(?i)\b(code|pin|passwor[dt])(\W{1,30}?)(\d{4,8})(#?)")
_SECRET_KEYS = {"code", "defaultcode", "password", "pin"}
MASK = "••••"


def mask_text(text: str) -> str:
    return _CODE_IN_TEXT.sub(lambda m: f"{m.group(1)}{m.group(2)}{MASK}", text)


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
