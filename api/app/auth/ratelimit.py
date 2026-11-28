"""In-memory sliding-window rate limit per client IP (single API process)."""

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status


class RateLimit:
    """FastAPI dependency: at most `max_calls` per `per_seconds` from one client IP."""

    def __init__(self, max_calls: int, per_seconds: float) -> None:
        self.max_calls = max_calls
        self.per_seconds = per_seconds
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def __call__(self, request: Request) -> None:
        key = request.client.host if request.client else "unknown"
        now = time.monotonic()
        window = self.hits[key]
        while window and window[0] <= now - self.per_seconds:
            window.popleft()
        if len(window) >= self.max_calls:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "too many requests")
        window.append(now)

    def reset(self) -> None:
        self.hits.clear()
