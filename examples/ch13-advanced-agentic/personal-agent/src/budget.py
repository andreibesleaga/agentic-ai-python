"""Per-run budget enforcement (ch13 §13.10.5 `runConfig`).

Three caps — tokens, iterations, wall-clock — behind one question the
orchestrator asks after every step: `budget.exceeded()`. Pure logic: the only
thing that could reach outside is the clock, and the clock is injected, so a
test can drive the wall-clock cap without sleeping. Port of `src/budget.ts`,
same constants.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from agent_types import Clock, Usage, monotonic_ms

BudgetReason = Literal["tokens", "iterations", "wallclock"]

# The TypeScript defaults, preserved exactly.
DEFAULT_MAX_TOKENS = 50_000
DEFAULT_MAX_ITERATIONS = 6
DEFAULT_MAX_WALL_CLOCK_MS = 30_000


@dataclass(frozen=True)
class BudgetOptions:
    """Overrides; `None` means "use the default constant"."""

    max_tokens: int | None = None
    max_iterations: int | None = None
    max_wall_clock_ms: int | None = None


@dataclass(frozen=True)
class BudgetSnapshot:
    """What the budget has spent so far — recorded on `llm.call` spans."""

    tokens_used: int
    iterations_used: int
    ms_remaining: float


class Budget:
    """Mutable spend counters plus the three immutable caps."""

    def __init__(
        self,
        options: BudgetOptions | None = None,
        clock: Clock = monotonic_ms,
    ) -> None:
        opts = options or BudgetOptions()
        self.max_tokens = opts.max_tokens or DEFAULT_MAX_TOKENS
        self.max_iterations = opts.max_iterations or DEFAULT_MAX_ITERATIONS
        self._clock = clock
        self.deadline = clock() + (opts.max_wall_clock_ms or DEFAULT_MAX_WALL_CLOCK_MS)
        self._tokens_used = 0
        self._iterations_used = 0

    def charge(self, usage: Usage) -> None:
        """Add one model call's tokens to the running total."""
        self._tokens_used += usage.input_tokens + usage.output_tokens

    def tick(self) -> None:
        """Count one trip round the orchestrator loop."""
        self._iterations_used += 1

    def exceeded(self) -> BudgetReason | None:
        """The first cap that has been blown, or `None` while all are intact."""
        if self._tokens_used > self.max_tokens:
            return "tokens"
        if self._iterations_used > self.max_iterations:
            return "iterations"
        if self._clock() > self.deadline:
            return "wallclock"
        return None

    def snapshot(self) -> BudgetSnapshot:
        return BudgetSnapshot(
            tokens_used=self._tokens_used,
            iterations_used=self._iterations_used,
            ms_remaining=max(0.0, self.deadline - self._clock()),
        )


def _positive_int(raw: str | None) -> int | None:
    """A budget override is only honoured when it parses to a positive int."""
    if not raw:
        return None
    try:
        value = int(raw)
    except ValueError:
        return None
    return value if value > 0 else None


def budget_from_env(env: Mapping[str, str] = os.environ) -> BudgetOptions:
    """Read the three overrides at the edge. `main.py` calls this once."""
    return BudgetOptions(
        max_tokens=_positive_int(env.get("BUDGET_MAX_TOKENS")),
        max_iterations=_positive_int(env.get("BUDGET_MAX_ITERATIONS")),
        max_wall_clock_ms=_positive_int(env.get("BUDGET_MAX_WALLCLOCK_MS")),
    )
