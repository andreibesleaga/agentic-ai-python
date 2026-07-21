"""Trace helper (ch03 patterns-sampler) - numbered, aligned step printer plus
an injectable :data:`Clock`. Production uses `time.perf_counter`; tests inject
a fixed fake so NO assertion ever depends on the wall clock. `time.time()` /
`datetime.now()` appear nowhere in this project's logic or tests.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

Clock = Callable[[], float]

# Production clock - monotonic, not wall-clock.
real_clock: Clock = time.perf_counter


class FakeClock:
    """Deterministic clock for tests: advances by a fixed step each call."""

    def __init__(self, start: float = 0.0, step: float = 10.0) -> None:
        self._t = start
        self._step = step

    def __call__(self) -> float:
        current = self._t
        self._t += self._step
        return current


@dataclass
class TraceLine:
    """A collected trace line, kept so callers/tests can inspect the run."""

    n: int
    step: str
    detail: Any = None


def _render(detail: Any) -> str:
    if detail is None:
        return ""
    if isinstance(detail, str):
        return detail
    return json.dumps(detail, default=str)


class Tracer:
    """`tracer.trace(step, detail?)` prints `[ 3] critic    {"score":78}` with
    a left-padded index and a right-padded step label, and records the line.
    Silent mode (used by tests) records without printing.
    """

    def __init__(self, silent: bool = False) -> None:
        self.silent = silent
        self.lines: list[TraceLine] = []
        self._n = 0

    def trace(self, step: str, detail: Any = None) -> None:
        self._n += 1
        self.lines.append(TraceLine(self._n, step, detail))
        if self.silent:
            return
        idx = str(self._n).rjust(2)
        label = step.ljust(18)
        body = _render(detail)
        print(f"[{idx}] {label}{body}".rstrip())
