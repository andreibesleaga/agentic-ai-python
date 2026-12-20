"""Fault injection for the validation reasoning loop: one scripted fault per test.

The real proposer and the real ``complete_json`` run against a stub endpoint
(``fault_stub.py``). Each test sends ONE fault on the first model call (every
later call returns a valid plan) and asserts what the code does today. Nothing
here uses the network, a clock or a sleep; the API key is a placeholder string.
"""

from __future__ import annotations

import asyncio
import random
from pathlib import Path

import pytest
from buffer import ExperienceBuffer
from fault_stub import FAULTS, FaultEndpoint, seeded_schedule
from loop import LoopContext, LoopResult, run_reasoning_loop
from propose import make_llm_proposer
from tools import REQUIRED_TOOLS, dispatch

FIXED_NOW = 1_700_000_000_000


def run(
    schedule: list[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> tuple[LoopResult, FaultEndpoint]:
    endpoint = FaultEndpoint(schedule)
    endpoint.install(monkeypatch)
    buffer = ExperienceBuffer(32, tmp_path / "b.json", rng=random.Random(11))
    result = asyncio.run(
        run_reasoning_loop(
            "test goal",
            LoopContext(
                propose=make_llm_proposer(api_key="placeholder", model="some/model"),
                dispatch=dispatch,
                buffer=buffer,
                required=list(REQUIRED_TOOLS),
                now=lambda: FIXED_NOW,
            ),
        )
    )
    return result, endpoint


def test_no_fault_converges_on_the_first_proposal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result, endpoint = run([], monkeypatch, tmp_path)
    assert (result.ok, result.iterations, endpoint.calls) == (True, 1, 1)


def test_a_connection_error_falls_back_to_a_scripted_plan_and_the_loop_converges(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result, endpoint = run(["call_error"], monkeypatch, tmp_path)
    # Scripted plan 1 is rejected; the next model call is valid.
    assert (result.ok, result.iterations, endpoint.calls) == (True, 2, 2)


def test_a_timeout_falls_back_to_a_scripted_plan_and_the_loop_converges(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result, endpoint = run(["timeout"], monkeypatch, tmp_path)
    assert (result.ok, result.iterations, endpoint.calls) == (True, 2, 2)


def test_a_rate_limit_is_not_retried_but_falls_back_to_a_scripted_plan(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result, endpoint = run(["rate_limit"], monkeypatch, tmp_path)
    assert (result.ok, result.iterations, endpoint.calls) == (True, 2, 2)  # no retry-after wait


def test_a_truncated_reply_is_unparseable_and_falls_back_to_a_scripted_plan(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result, endpoint = run(["truncated"], monkeypatch, tmp_path)
    assert (result.ok, result.iterations, endpoint.calls) == (True, 2, 2)


def test_a_reply_that_is_not_json_falls_back_to_a_scripted_plan(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result, endpoint = run(["invalid_json"], monkeypatch, tmp_path)
    assert (result.ok, result.iterations, endpoint.calls) == (True, 2, 2)


def test_json_of_the_wrong_shape_is_rejected_by_the_schema_gate_and_asked_again(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result, endpoint = run(["wrong_shape"], monkeypatch, tmp_path)
    # No scripted fallback here: the bad plan itself reaches the loop and is rejected.
    assert (result.ok, result.iterations, endpoint.calls) == (True, 2, 2)


def test_an_empty_reply_falls_back_to_a_scripted_plan(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result, endpoint = run(["empty"], monkeypatch, tmp_path)
    assert (result.ok, result.iterations, endpoint.calls) == (True, 2, 2)


def test_a_reply_wrapped_in_prose_and_a_code_fence_is_not_unwrapped(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result, endpoint = run(["noisy"], monkeypatch, tmp_path)
    # json.loads rejects the wrapper, so the valid plan inside it is thrown away.
    assert (result.ok, result.iterations, endpoint.calls) == (True, 2, 2)


def test_the_same_seed_gives_the_same_schedule() -> None:
    first = seeded_schedule(7, 20, 0.3, FAULTS)
    assert first == seeded_schedule(7, 20, 0.3, FAULTS)
    assert first != seeded_schedule(8, 20, 0.3, FAULTS)
    assert set(first) <= {"ok", *FAULTS}
