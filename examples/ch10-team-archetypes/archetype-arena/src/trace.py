"""
Trace helper + injectable clock (Ch 10 runnable).

`trace()` prints aligned, numbered steps so an offline run reads as a story.
`Clock` is the only source of "now" in the codebase -- production uses
`time.perf_counter`, tests inject a `FakeClock` with fixed timestamps, so no
assertion ever depends on the wall clock.
"""

from __future__ import annotations

import json
import time
from typing import Protocol


class Clock(Protocol):
    def now(self) -> float: ...


class SystemClock:
    """Production clock -- monotonic milliseconds."""

    def now(self) -> float:
        return time.perf_counter() * 1000.0


system_clock = SystemClock()


class FakeClock:
    """
    Deterministic clock for tests. Returns the scripted timestamps in order;
    once the script is exhausted it repeats the final value (so a run that
    calls `now()` more often than expected still never throws or drifts).
    """

    def __init__(self, times: list[float]) -> None:
        if not times:
            raise ValueError("FakeClock needs at least one timestamp")
        self._times = list(times)
        self._i = 0

    def now(self) -> float:
        t = self._times[min(self._i, len(self._times) - 1)]
        self._i += 1
        return t


_counter = 0


def reset_trace() -> None:
    """Reset the step counter -- call at the start of each run for clean numbering."""
    global _counter
    _counter = 0


def trace(step: str, detail: object = None) -> None:
    """Print an aligned, numbered trace step: `[3] critic  score=78`."""
    global _counter
    _counter += 1
    n = f"[{_counter}]".ljust(5)
    label = step.ljust(22)
    if detail is None:
        suffix = ""
    elif isinstance(detail, str):
        suffix = detail
    else:
        suffix = json.dumps(detail)
    print(f"{n}{label}{suffix}".rstrip())
