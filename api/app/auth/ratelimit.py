"""In-memory sliding-window rate limit per client IP or per key (single API process)."""

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

MAX_KEYS = 10_000


class RateLimit:
    """FastAPI dependency: at most `max_calls` per `per_seconds` from one client IP."""

    def __init__(self, max_calls: int, per_seconds: float) -> None:
        self.max_calls = max_calls
        self.per_seconds = per_seconds
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def __call__(self, request: Request) -> None:
        self.hit(request.client.host if request.client else "unknown")

    def hit(self, key: str) -> None:
        now = time.monotonic()
        if len(self.hits) > MAX_KEYS:
            self._prune(now)
        window = self.hits[key]
        while window and window[0] <= now - self.per_seconds:
            window.popleft()
        if len(window) >= self.max_calls:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "too many requests")
        window.append(now)

    def _prune(self, now: float) -> None:
        stale = [k for k, w in self.hits.items() if not w or w[-1] <= now - self.per_seconds]
        for k in stale:
            del self.hits[k]

    def reset(self) -> None:
        self.hits.clear()
