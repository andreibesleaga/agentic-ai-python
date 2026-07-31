"""Budget tracker — pure logic with an injectable clock.

The wall-clock cap is the interesting one: `FakeClock` makes time move on
demand, so the test that proves a 30-second budget expires runs in microseconds
and never flakes.
"""

from __future__ import annotations

import pytest
from agent_types import Usage
from budget import (
    DEFAULT_MAX_ITERATIONS,
    DEFAULT_MAX_TOKENS,
    DEFAULT_MAX_WALL_CLOCK_MS,
    Budget,
    BudgetOptions,
    budget_from_env,
)


class FakeClock:
    """Milliseconds that only move when the test says so."""

    def __init__(self, now: float = 0.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def test_the_typescript_defaults_are_preserved() -> None:
    budget = Budget(clock=FakeClock())
    assert (DEFAULT_MAX_TOKENS, DEFAULT_MAX_ITERATIONS) == (50_000, 6)
    assert DEFAULT_MAX_WALL_CLOCK_MS == 30_000
    assert budget.max_tokens == 50_000
    assert budget.max_iterations == 6
    assert budget.deadline == 30_000


def test_a_fresh_budget_is_not_exceeded() -> None:
    assert Budget(clock=FakeClock()).exceeded() is None


def test_tokens_are_charged_from_both_directions() -> None:
    budget = Budget(BudgetOptions(max_tokens=100), clock=FakeClock())
    budget.charge(Usage(input_tokens=60, output_tokens=40))
    assert budget.exceeded() is None  # exactly at the cap is still allowed
    assert budget.snapshot().tokens_used == 100

    budget.charge(Usage(input_tokens=1))
    assert budget.exceeded() == "tokens"


def test_iterations_are_capped() -> None:
    budget = Budget(BudgetOptions(max_iterations=2), clock=FakeClock())
    budget.tick()
    budget.tick()
    assert budget.exceeded() is None
    budget.tick()
    assert budget.exceeded() == "iterations"
    assert budget.snapshot().iterations_used == 3


def test_the_wall_clock_cap_fires_without_sleeping() -> None:
    clock = FakeClock()
    budget = Budget(BudgetOptions(max_wall_clock_ms=1_000), clock=clock)

    clock.now = 1_000
    assert budget.exceeded() is None
    assert budget.snapshot().ms_remaining == 0

    clock.now = 1_001
    assert budget.exceeded() == "wallclock"


def test_tokens_are_reported_before_iterations_before_the_clock() -> None:
    """The order of the checks is the order of the reasons — pinned, because
    the failure message the user sees depends on it."""
    clock = FakeClock()
    budget = Budget(
        BudgetOptions(max_tokens=1, max_iterations=1, max_wall_clock_ms=1), clock=clock
    )
    budget.charge(Usage(input_tokens=99))
    budget.tick()
    budget.tick()
    clock.now = 999
    assert budget.exceeded() == "tokens"


def test_snapshot_never_reports_negative_time_remaining() -> None:
    clock = FakeClock()
    budget = Budget(BudgetOptions(max_wall_clock_ms=10), clock=clock)
    clock.now = 5_000
    assert budget.snapshot().ms_remaining == 0


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("2500", 2500), ("", None), ("0", None), ("-5", None), ("not-a-number", None)],
)
def test_budget_from_env_only_honours_positive_integers(raw: str, expected: int | None) -> None:
    options = budget_from_env({"BUDGET_MAX_TOKENS": raw})
    assert options.max_tokens == expected


def test_budget_from_env_reads_all_three_variables() -> None:
    options = budget_from_env(
        {
            "BUDGET_MAX_TOKENS": "10",
            "BUDGET_MAX_ITERATIONS": "3",
            "BUDGET_MAX_WALLCLOCK_MS": "500",
        }
    )
    assert options == BudgetOptions(max_tokens=10, max_iterations=3, max_wall_clock_ms=500)


def test_an_empty_environment_yields_the_defaults() -> None:
    budget = Budget(budget_from_env({}), clock=FakeClock())
    assert budget.max_tokens == DEFAULT_MAX_TOKENS
    assert budget.max_iterations == DEFAULT_MAX_ITERATIONS
