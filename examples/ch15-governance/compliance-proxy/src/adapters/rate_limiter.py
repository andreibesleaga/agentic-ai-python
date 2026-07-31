"""Per-agent rate limiting — the Python stand-in for `@fastify/rate-limit`.

Fastify gets this from a plugin; FastAPI has no equivalent in the dependency
set this repo allows, so here is the whole thing: one sliding window of hit
timestamps per key, keyed by the JWT `sub` claim so two agents behind the same
NAT do not share a budget.

Same shape as every other timing component in this example — the clock is
injected, so the tests never sleep.
"""

from __future__ import annotations

import math

from domain.types import Clock
from infrastructure.sliding_window_breaker import monotonic_ms


class SlidingWindowRateLimiter:
    def __init__(self, max_requests: int, window_ms: float, now: Clock = monotonic_ms) -> None:
        self.max_requests = max_requests
        self.window_ms = window_ms
        self.now = now
        self.hits: dict[str, list[float]] = {}

    def check(self, key: str) -> int | None:
        """Record a hit and return `None`, or the retry-after delay in ms if over budget."""
        current = self.now()
        cutoff = current - self.window_ms
        recent = [stamp for stamp in self.hits.get(key, []) if stamp > cutoff]

        if len(recent) >= self.max_requests:
            self.hits[key] = recent
            return math.ceil(recent[0] + self.window_ms - current)

        recent.append(current)
        self.hits[key] = recent
        return None
