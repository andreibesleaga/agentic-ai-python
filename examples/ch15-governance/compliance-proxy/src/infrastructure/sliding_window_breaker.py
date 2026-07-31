"""Sliding-window circuit breaker. Port of `src/infrastructure/sliding-window-breaker.ts`.

Adapted from Chapter 9's `kaiban-distributed`. Opens when the failure count
*inside the window* reaches the threshold, and auto-recovers as old failures
age out — there is no timer and no half-open state to reason about.

The one change from the TypeScript original: the clock is injected. Production
passes a monotonic millisecond clock (never the wall clock, which can jump);
tests pass a list-driven fake, so no assertion in this project depends on real
elapsed time.
"""

from __future__ import annotations

import time

from domain.types import Clock


def monotonic_ms() -> float:
    """Production clock: monotonic milliseconds."""
    return time.monotonic() * 1000.0


class SlidingWindowBreaker:
    def __init__(self, threshold: int, window_ms: float, now: Clock = monotonic_ms) -> None:
        self.threshold = threshold
        self.window_ms = window_ms
        self.now = now
        self.failures: list[float] = []
        self.opened = False

    def record_success(self) -> None:
        self._prune_old()
        if self.opened and len(self.failures) < self.threshold:
            self.opened = False

    def record_failure(self) -> None:
        self.failures.append(self.now())
        if not self.opened and len(self.failures) >= self.threshold:
            self.opened = True

    def is_open(self) -> bool:
        self._prune_old()
        if self.opened and len(self.failures) < self.threshold:
            self.opened = False
        return self.opened

    def _prune_old(self) -> None:
        cutoff = self.now() - self.window_ms
        self.failures = [stamp for stamp in self.failures if stamp > cutoff]
