"""Request rate limiting for abuse-prone endpoints (login, registration, password reset).

`InMemoryRateLimiter` is correct for a single API instance. When the API runs as
several instances, swap in a Redis-backed implementation of `RateLimiter`
(planned with the worker infrastructure in Phase 7); callers do not change.
"""

import asyncio
import math
import time
from collections import defaultdict, deque
from typing import Protocol

from app.core.errors import RateLimitedError


class RateLimiter(Protocol):
    async def hit(self, key: str, limit: int, window_seconds: int) -> None:
        """Record one request for `key`; raise RateLimitedError when over the limit."""
        ...


class InMemoryRateLimiter:
    """Sliding-window limiter held in process memory."""

    def __init__(self) -> None:
        self._hits: defaultdict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def hit(self, key: str, limit: int, window_seconds: int) -> None:
        now = time.monotonic()
        window_start = now - window_seconds
        async with self._lock:
            timestamps = self._hits[key]
            while timestamps and timestamps[0] <= window_start:
                timestamps.popleft()
            if len(timestamps) >= limit:
                retry_after = math.ceil(timestamps[0] + window_seconds - now)
                raise RateLimitedError(retry_after_seconds=max(retry_after, 1))
            timestamps.append(now)

    def reset(self) -> None:
        self._hits.clear()
