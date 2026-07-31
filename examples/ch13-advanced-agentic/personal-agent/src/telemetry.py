"""Minimal OTel-shaped span emitter (ch13).

Writes one JSON line per span to stderr — stdout is reserved for MCP protocol
bytes and CLI reply text. Chapter 14 swaps this module for a real OpenTelemetry
SDK and *no call site changes*, which is the whole point of keeping the
`span(name, attrs, fn)` shape here. Port of `src/telemetry.ts`.

The clock and the output stream are both injected, so tests assert on span
names and ordering without touching the wall clock or polluting stderr.
"""

from __future__ import annotations

import inspect
import json
import sys
from collections.abc import Awaitable, Callable
from typing import Any, TextIO, TypeVar

from agent_types import Clock, Span, monotonic_ms

T = TypeVar("T")


class Telemetry:
    """Collects spans for one run and emits each as it closes."""

    def __init__(self, clock: Clock = monotonic_ms, out: TextIO | None = None) -> None:
        self._clock = clock
        self._out = out if out is not None else sys.stderr
        self._spans: list[Span] = []

    async def span(
        self,
        name: str,
        attrs: dict[str, Any],
        fn: Callable[[], Awaitable[T] | T],
    ) -> T:
        """Time `fn`, record a span, and return its value.

        `fn` may be synchronous (the pairing store) or a coroutine function
        (the LLM and MCP calls) — the same latitude the TypeScript
        `() => Promise<T> | T` signature gives. A raised exception still
        produces a span, tagged with `error`, before it propagates.
        """
        start = self._clock()
        try:
            result: Any = fn()
            if inspect.isawaitable(result):
                result = await result
        except Exception as exc:
            self._record(Span(name, {**attrs, "error": str(exc)}, self._clock() - start))
            raise
        self._record(Span(name, attrs, self._clock() - start))
        return result

    def trace(self) -> list[Span]:
        """A copy of the spans recorded so far, in closing order."""
        return list(self._spans)

    def _record(self, span: Span) -> None:
        self._spans.append(span)
        self._out.write(json.dumps({"span": span.name, "attrs": span.attrs, "ms": span.ms}) + "\n")
