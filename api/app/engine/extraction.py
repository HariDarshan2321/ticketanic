"""Call the async A3 extractors from the engine's sync code, with a tight time budget."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

TIMEOUT_S = 5  # per model attempt; the engine holds the clock lock meanwhile
TOTAL_S = 12


def run_extractor[T](fn: Callable[..., Awaitable[T]], *args: Any, **kwargs: Any) -> tuple[T, bool]:
    """Return (result, live). A fresh client per call: its async pool belongs to this loop."""
    from app.extract.gemini import GeminiClient, GeminiMode, GeminiSettings

    client = GeminiClient(GeminiSettings(timeout_s=TIMEOUT_S, attempts=1))
    live = client.mode is GeminiMode.LIVE
    result = asyncio.run(asyncio.wait_for(fn(*args, gemini=client, **kwargs), TOTAL_S))
    return result, live
