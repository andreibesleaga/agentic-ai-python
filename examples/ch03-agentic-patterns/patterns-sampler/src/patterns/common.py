"""Shared contract for the eight pattern demos."""

from __future__ import annotations

from dataclasses import dataclass, field
from trace import Clock, TraceLine, Tracer, real_clock
from typing import Generic, TypeVar

D = TypeVar("D")


@dataclass
class RunOpts:
    """clock: injected clock (tests pass a FakeClock). Defaults to a
    monotonic clock. silent: when True, record the trace without printing
    (tests)."""

    clock: Clock | None = None
    silent: bool = False


@dataclass
class PatternResult(Generic[D]):
    title: str
    """Human title, e.g. "01 - Five-Step Loop"."""
    summary: str
    """One-line outcome for the top-level runner."""
    lines: list[TraceLine] = field(default_factory=list)
    """The recorded trace lines."""
    calls: int = 0
    """Number of LLM calls the demo made."""
    data: D = None  # type: ignore[assignment]
    """Pattern-specific outcome the tests assert on."""


def runtime(opts: RunOpts | None = None) -> tuple[Tracer, Clock]:
    """Build the tracer + clock a `run()` uses, honoring RunOpts."""
    opts = opts or RunOpts()
    tracer = Tracer(opts.silent)
    clock = opts.clock or real_clock
    return tracer, clock
