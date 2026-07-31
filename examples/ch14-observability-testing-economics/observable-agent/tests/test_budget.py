"""Port of the TypeScript `tests/budget.test.ts` — §14.9.1 acceptance (b).

The three hard guardrails, each proven to fire: token budget, iteration cap,
wall clock. The wall-clock case uses a synthetic `now` — no `sleep`, no real
elapsed time, so the assertion is exact rather than "probably".
"""

from __future__ import annotations

import math

from agent import run_agent
from config import MAX_ITERATIONS, MAX_TOKENS, MAX_WALL_CLOCK_MS
from fakes import FakeChatResponse, make_fake_agent_client, make_fake_verifier_client


def test_returns_budget_exhausted_once_total_tokens_hit_max_tokens() -> None:
    # Two iterations each spending more than half the budget → the second pushes
    # the total ≥ MAX_TOKENS, and the third iteration's guard fires first thing.
    big = math.ceil(MAX_TOKENS / 2) + 1
    client = make_fake_agent_client(
        [
            FakeChatResponse(content="thinking 1", prompt_tokens=0, completion_tokens=big),
            FakeChatResponse(content="thinking 2", prompt_tokens=0, completion_tokens=big),
            FakeChatResponse(content="noop", prompt_tokens=0, completion_tokens=0),
        ]
    )

    result = run_agent(
        "test goal",
        client=client,
        verifier_client=make_fake_verifier_client("PASS"),
    )

    assert result.ok is False
    assert result.reason == "budget-exhausted"
    assert result.total_tokens >= MAX_TOKENS


def test_returns_iteration_cap_if_the_model_never_emits_final() -> None:
    client = make_fake_agent_client(
        [FakeChatResponse(content="still thinking", prompt_tokens=1, completion_tokens=1)]
    )

    result = run_agent(
        "test goal",
        client=client,
        verifier_client=make_fake_verifier_client("PASS"),
    )

    assert result.ok is False
    assert result.reason == "iteration-cap"
    assert result.iterations == MAX_ITERATIONS
    assert len(client.calls) == MAX_ITERATIONS


def test_returns_wall_clock_exceeded_when_synthetic_now_runs_past_the_cap() -> None:
    client = make_fake_agent_client(
        [FakeChatResponse(content="noop", prompt_tokens=0, completion_tokens=0)]
    )

    # Fake clock: first call = t0, then every subsequent call adds 2x the cap.
    state = {"t": 0.0}

    def now() -> float:
        value = state["t"]
        state["t"] += MAX_WALL_CLOCK_MS * 2
        return value

    result = run_agent(
        "test goal",
        client=client,
        verifier_client=make_fake_verifier_client("PASS"),
        now=now,
    )

    assert result.ok is False
    assert result.reason == "wall-clock-exceeded"
