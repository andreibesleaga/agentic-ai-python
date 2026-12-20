"""A model client that fails on a schedule, for the fault-injection tests.

It has the same shape as the SDK slice the loop uses (``client.messages.create``)
and is meant to be handed to ``SafeAnthropic(client=...)`` as the "real" client.
Call by call it follows a schedule: ``ok`` answers like the example's offline
client; any other entry is a fault. When the schedule is used up, every further
call is ``ok``. No clock, no network, no key, no sleeping.
"""

from __future__ import annotations

from typing import Any

import anthropic
import httpx
from llm import (
    DEFAULT_MODEL,
    OFFLINE_ANSWER,
    Message,
    OfflineMessages,
    ToolSchema,
    text_message,
    tool_use_message,
)

FAULTS = (
    "call_error",
    "timeout",
    "rate_limit",
    "truncated",
    "invalid_json",
    "wrong_shape",
    "empty",
    "noisy",
)

# The SDK builds its errors from its own bundled HTTP types; the plain httpx
# objects below carry the same fields, so the type checker is told to accept them.
_REQUEST = httpx.Request("POST", "https://api.anthropic.com/v1/messages")


def seeded_schedule(seed: int, length: int, rate: float, faults: tuple[str, ...]) -> list[str]:
    """The same generator in every language: a seed means the same schedule."""
    state = seed
    schedule: list[str] = []
    for _ in range(length):
        state = (1103515245 * state + 12345) % 2**31
        u = state / 2**31
        schedule.append("ok" if u >= rate else faults[state % len(faults)])
    return schedule


class FaultMessages:
    """``messages`` namespace that follows a schedule and counts its calls."""

    def __init__(self, schedule: list[str]) -> None:
        self._schedule = list(schedule)
        self._ok = OfflineMessages()
        self.calls = 0

    async def create(
        self,
        *,
        model: str,
        max_tokens: int,
        messages: list[Message],
        tools: list[ToolSchema] | None = None,
    ) -> Any:
        self.calls += 1
        entry = self._schedule.pop(0) if self._schedule else "ok"
        if entry == "ok":
            return await self._ok.create(
                model=model, max_tokens=max_tokens, messages=messages, tools=tools
            )
        return _fault(entry)


class FaultClient:
    """Test double for ``anthropic.AsyncAnthropic`` driven by a schedule."""

    def __init__(self, schedule: list[str]) -> None:
        self.messages = FaultMessages(schedule)


def _fault(name: str) -> dict[str, Any]:
    if name == "call_error":
        raise anthropic.APIConnectionError(request=_REQUEST)  # type: ignore[arg-type]
    if name == "timeout":
        raise anthropic.APITimeoutError(request=_REQUEST)  # type: ignore[arg-type]
    if name == "rate_limit":
        response = httpx.Response(429, headers={"retry-after": "1"}, request=_REQUEST)
        raise anthropic.RateLimitError(
            "injected: rate limited",
            response=response,  # type: ignore[arg-type]
            body=None,
        )
    if name == "truncated":
        reply = text_message(OFFLINE_ANSWER[: len(OFFLINE_ANSWER) // 2])
        reply["stop_reason"] = "max_tokens"
        return reply
    if name == "invalid_json":
        # The reply is prose, so "not JSON" means no usable content block.
        return {**text_message(""), "content": []}
    if name == "wrong_shape":
        # A tool call whose required field "query" is missing.
        reply = tool_use_message("toolu_fault", "unused", model=DEFAULT_MODEL)
        reply["content"][0]["input"] = {}
        return reply
    if name == "empty":
        return text_message("")
    if name == "noisy":
        return text_message(f"Here is the answer.\n```\n{OFFLINE_ANSWER}\n```\nHope that helps.")
    raise ValueError(f"unknown fault: {name}")
