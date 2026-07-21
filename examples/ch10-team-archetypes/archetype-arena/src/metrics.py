"""
Per-run metrics collector (Ch 10 - "metrics to capture per trial").

One collector per archetype run. It records wall-clock latency (via an
injected `Clock`, never `time.time`), total LLM calls, prompt/completion
tokens from real `usage`, and -- the pedagogically important one --
*coordination calls*: LLM calls that do not themselves produce a final
`draft_reply` (classification, bids, votes, QA). The gap between total calls
and coordination calls is the "resolution calls" that actually did the work.
"""

from __future__ import annotations

from dataclasses import dataclass
from trace import Clock

from llm import Usage


@dataclass
class Metrics:
    archetype: str
    wall_ms: float
    llm_calls: int
    coord_calls: int
    resolve_calls: int  # llm_calls - coord_calls: calls that produced a candidate draft_reply.
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    tickets_resolved: int


class MetricsCollector:
    def __init__(self, archetype: str, clock: Clock) -> None:
        self._archetype = archetype
        self._clock = clock
        self._started_at = 0.0
        self._ended_at = 0.0
        self._llm_calls = 0
        self._coord_calls = 0
        self._prompt_tokens = 0
        self._completion_tokens = 0
        self._resolved: set[str] = set()

    def start(self) -> None:
        """Stamp the run's start."""
        self._started_at = self._clock.now()

    def finish(self) -> None:
        """Stamp the run's end."""
        self._ended_at = self._clock.now()

    def record(self, usage: Usage, kind: str, calls: int = 1) -> None:
        """
        Record `n` underlying LLM calls of one kind ("coord" or "resolve"),
        with their summed usage. `agent.ask()` may make two calls
        (retry-once), so `calls` can be > 1.
        """
        self._llm_calls += calls
        if kind == "coord":
            self._coord_calls += calls
        self._prompt_tokens += usage.prompt_tokens
        self._completion_tokens += usage.completion_tokens

    def resolve_ticket(self, ticket_id: str) -> None:
        """Mark a ticket as having a final resolution. Idempotent per ticket id."""
        self._resolved.add(ticket_id)

    def tickets_resolved(self) -> int:
        return len(self._resolved)

    def snapshot(self) -> Metrics:
        return Metrics(
            archetype=self._archetype,
            wall_ms=self._ended_at - self._started_at,
            llm_calls=self._llm_calls,
            coord_calls=self._coord_calls,
            resolve_calls=self._llm_calls - self._coord_calls,
            prompt_tokens=self._prompt_tokens,
            completion_tokens=self._completion_tokens,
            total_tokens=self._prompt_tokens + self._completion_tokens,
            tickets_resolved=len(self._resolved),
        )
