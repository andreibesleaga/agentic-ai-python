"""The injectable clock (ch05 memory-data).

Everything in this example that depends on *when* something happened — the
`createdAt` stamp on a memory, the recency-decay term, the ingestion
timestamp, telemetry latency — reads time through a `Clock` callable instead
of calling the wall clock inline. Production passes :func:`real_clock`; tests
pass :class:`FixedClock` with a hard-coded past timestamp, so not one
assertion in this project depends on the wall clock.

The unit is **Unix milliseconds**, matching the TypeScript original's
`Date.now()` so the decay formula's `age / 1000` stays literally identical.
"""

from __future__ import annotations

import time
from collections.abc import Callable

Clock = Callable[[], float]

# One second in Unix milliseconds — the unit conversion the decay term needs.
MS_PER_SECOND = 1_000.0


def real_clock() -> float:
    """Wall clock in Unix milliseconds — the Python equivalent of `Date.now()`.

    This is the *only* wall-clock read in the example, and it is only ever the
    default argument: every test injects a :class:`FixedClock` instead.
    """
    return time.time() * MS_PER_SECOND


class FixedClock:
    """Deterministic clock: time frozen at `instant`, forever.

    Tests that need age to advance pass explicit `now=` values to
    `store()` / `retrieve()` rather than letting a clock tick, which keeps the
    interesting number visible in the test body instead of hidden in a fixture.
    """

    def __init__(self, instant: float) -> None:
        self._instant = instant

    def __call__(self) -> float:
        return self._instant
