"""Port of the TypeScript `tests/circuit-breaker.test.ts` — §14.9.1 acceptance (c)."""

from __future__ import annotations

import math

from agent import run_agent
from config import DEGRADE_AT, MAX_TOKENS, PRIMARY_MODEL, SMALL_MODEL
from fakes import FakeChatResponse, make_fake_agent_client, make_fake_verifier_client


def test_degrades_from_primary_to_small_once_total_tokens_crosses_degrade_at() -> None:
    # Iteration 0: spend just over 75 % of MAX_TOKENS in one shot.
    # Iteration 1: the guard at the top of the loop sees the threshold and swaps
    # `model` from PRIMARY to SMALL before the chat.completions.create call, so
    # the recorded `model` on call #1 is SMALL.
    just_over_threshold = math.ceil(MAX_TOKENS * DEGRADE_AT) + 1
    client = make_fake_agent_client(
        [
            FakeChatResponse(
                content="still thinking",
                prompt_tokens=0,
                completion_tokens=just_over_threshold,
            ),
            FakeChatResponse(content="FINAL: 42", prompt_tokens=1, completion_tokens=1),
        ]
    )

    result = run_agent(
        "test goal",
        client=client,
        verifier_client=make_fake_verifier_client("PASS"),
    )

    assert len(client.calls) >= 2
    assert client.calls[0].model == PRIMARY_MODEL
    assert client.calls[1].model == SMALL_MODEL
    assert result.ok is True
    assert result.output == "42"


def test_does_not_degrade_if_total_tokens_stays_below_degrade_at() -> None:
    well_below = 100
    client = make_fake_agent_client(
        [
            FakeChatResponse(
                content="FINAL: ok", prompt_tokens=0, completion_tokens=well_below
            )
        ]
    )

    result = run_agent(
        "test goal",
        client=client,
        verifier_client=make_fake_verifier_client("PASS"),
    )

    assert result.ok is True
    assert client.calls[0].model == PRIMARY_MODEL
