"""Port of `tests/unit/sliding-window-breaker.test.ts`.

Vitest fakes the timers; here the clock is a constructor argument, so the same
scenarios read as plain function calls with no global patching.
"""

from __future__ import annotations

from fakes import FakeClock
from infrastructure.sliding_window_breaker import SlidingWindowBreaker


def test_starts_closed() -> None:
    breaker = SlidingWindowBreaker(3, 60_000, FakeClock())
    assert breaker.is_open() is False


def test_opens_after_threshold_failures_within_window() -> None:
    breaker = SlidingWindowBreaker(3, 60_000, FakeClock())
    breaker.record_failure()
    breaker.record_failure()
    assert breaker.is_open() is False
    breaker.record_failure()
    assert breaker.is_open() is True


def test_auto_recovers_when_failures_expire_out_of_window() -> None:
    clock = FakeClock()
    breaker = SlidingWindowBreaker(3, 10_000, clock)
    breaker.record_failure()
    breaker.record_failure()
    breaker.record_failure()
    assert breaker.is_open() is True

    clock.advance(11_000)
    assert breaker.is_open() is False


def test_closes_on_success_when_failures_drop_below_threshold() -> None:
    clock = FakeClock()
    breaker = SlidingWindowBreaker(3, 60_000, clock)
    breaker.record_failure()
    breaker.record_failure()
    breaker.record_failure()
    assert breaker.is_open() is True

    clock.advance(61_000)
    breaker.record_success()
    assert breaker.is_open() is False


def test_stays_closed_with_failures_below_threshold() -> None:
    breaker = SlidingWindowBreaker(5, 60_000, FakeClock())
    breaker.record_failure()
    breaker.record_failure()
    breaker.record_failure()
    assert breaker.is_open() is False


def test_does_not_count_expired_failures_toward_threshold() -> None:
    clock = FakeClock()
    breaker = SlidingWindowBreaker(3, 10_000, clock)
    breaker.record_failure()
    breaker.record_failure()
    clock.advance(11_000)
    breaker.record_failure()
    assert breaker.is_open() is False  # only 1 failure inside the window


def test_defaults_to_a_monotonic_clock() -> None:
    """Production never passes a clock — and must never read the wall clock."""
    breaker = SlidingWindowBreaker(2, 60_000)
    breaker.record_failure()
    assert breaker.is_open() is False
    breaker.record_failure()
    assert breaker.is_open() is True
