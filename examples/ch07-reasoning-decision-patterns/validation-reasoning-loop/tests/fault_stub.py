"""A model endpoint that fails on a schedule, for the fault-injection tests.

The example's model call is one HTTP POST made by ``llm.complete_json``. This
stub stands in for ``httpx.AsyncClient.post`` (``install`` patches it), so the
real ``complete_json`` and the real proposer run. Call by call it follows a
schedule: ``ok`` answers with a valid plan; any other entry is a fault. When the
schedule is used up, every further call is ``ok``. No clock, no network, no key,
no sleeping.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from propose import SCRIPTED_PLANS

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

_REQUEST = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
VALID_PLAN_TEXT = json.dumps(SCRIPTED_PLANS[2])


def seeded_schedule(seed: int, length: int, rate: float, faults: tuple[str, ...]) -> list[str]:
    """The same generator in every language: a seed means the same schedule."""
    state = seed
    schedule: list[str] = []
    for _ in range(length):
        state = (1103515245 * state + 12345) % 2**31
        u = state / 2**31
        schedule.append("ok" if u >= rate else faults[state % len(faults)])
    return schedule


def _reply(text: str, finish_reason: str = "stop") -> httpx.Response:
    body = {"choices": [{"message": {"content": text}, "finish_reason": finish_reason}]}
    return httpx.Response(200, json=body, request=_REQUEST)


def _fault(name: str) -> httpx.Response:
    if name == "call_error":
        raise httpx.ConnectError("injected: provider error", request=_REQUEST)
    if name == "timeout":
        raise httpx.ReadTimeout("injected: timed out", request=_REQUEST)
    if name == "rate_limit":
        return httpx.Response(429, headers={"retry-after": "1"}, request=_REQUEST)
    if name == "truncated":
        return _reply(VALID_PLAN_TEXT[: len(VALID_PLAN_TEXT) // 2], finish_reason="length")
    if name == "invalid_json":
        return _reply("{not json")
    if name == "wrong_shape":
        return _reply(json.dumps({"steps": "search then draft"}))
    if name == "empty":
        return _reply("")
    if name == "noisy":
        return _reply(f"Here is the plan.\n```json\n{VALID_PLAN_TEXT}\n```\nHope that helps.")
    raise ValueError(f"unknown fault: {name}")


class FaultEndpoint:
    """Follows the schedule and counts the model calls it receives."""

    def __init__(self, schedule: list[str]) -> None:
        self._schedule = list(schedule)
        self.calls = 0

    async def post(self, *args: Any, **kwargs: Any) -> httpx.Response:
        self.calls += 1
        entry = self._schedule.pop(0) if self._schedule else "ok"
        if entry == "ok":
            return _reply(VALID_PLAN_TEXT)
        return _fault(entry)

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        endpoint = self

        async def post(
            self: httpx.AsyncClient, url: str, *args: Any, **kwargs: Any
        ) -> httpx.Response:
            return await endpoint.post(url, *args, **kwargs)

        monkeypatch.setattr(httpx.AsyncClient, "post", post)
