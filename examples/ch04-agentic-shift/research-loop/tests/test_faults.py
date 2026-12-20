"""Fault injection for the research loop: one scripted model fault per test.

The loop is given ``SafeAnthropic`` wrapped around a stub that fails on a
schedule, which is how the example runs with a key. Each test sends ONE fault on
the first model call (every later call is fine) and asserts what the code does
today. Nothing here uses the network, a key, a clock or a sleep.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
import tools
from checkpoint import CheckpointStore
from fault_stub import FAULTS, FaultClient, seeded_schedule
from llm import DEFAULT_MODEL, OFFLINE_ANSWER, SafeAnthropic
from loop import LoopConfig, run_loop
from pydantic import ValidationError

CONFIG = LoopConfig(model=DEFAULT_MODEL)


@pytest.fixture(autouse=True)
def _no_search_latency(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tools, "SEARCH_LATENCY_SECONDS", 0)


def run(schedule: list[str], tmp_path: Path) -> tuple[str, FaultClient]:
    client = FaultClient(schedule)
    answer = asyncio.run(
        run_loop(
            "t-fault",
            "Any question",
            client=SafeAnthropic(client=client),
            store=CheckpointStore(tmp_path),
            config=CONFIG,
        )
    )
    return answer, client


def test_a_connection_error_falls_back_to_the_offline_loop_and_finishes(tmp_path: Path) -> None:
    answer, client = run(["call_error"], tmp_path)
    assert answer == OFFLINE_ANSWER
    # Call 1 fails and the fallback answers; the stub is then called twice more.
    assert client.messages.calls == 3


def test_a_timeout_falls_back_to_the_offline_loop_and_finishes(tmp_path: Path) -> None:
    answer, client = run(["timeout"], tmp_path)
    assert answer == OFFLINE_ANSWER
    assert client.messages.calls == 3


def test_a_rate_limit_is_not_retried_but_falls_back_to_the_offline_loop(tmp_path: Path) -> None:
    answer, client = run(["rate_limit"], tmp_path)
    assert answer == OFFLINE_ANSWER
    assert client.messages.calls == 3  # no wait and no retry of the failed call


def test_a_truncated_reply_is_accepted_as_the_answer(tmp_path: Path) -> None:
    answer, client = run(["truncated"], tmp_path)
    assert answer == OFFLINE_ANSWER[: len(OFFLINE_ANSWER) // 2]  # stop reason max_tokens is ignored
    assert client.messages.calls == 1


def test_a_reply_without_content_blocks_ends_with_an_empty_answer(tmp_path: Path) -> None:
    answer, client = run(["invalid_json"], tmp_path)
    assert answer == ""
    assert client.messages.calls == 1


def test_a_tool_call_with_a_missing_field_raises_a_validation_error(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        run(["wrong_shape"], tmp_path)


def test_an_empty_reply_ends_with_an_empty_answer(tmp_path: Path) -> None:
    answer, client = run(["empty"], tmp_path)
    assert answer == ""
    assert client.messages.calls == 1


def test_a_reply_wrapped_in_prose_and_a_code_fence_is_returned_as_it_is(tmp_path: Path) -> None:
    answer, client = run(["noisy"], tmp_path)
    assert answer.startswith("Here is the answer.\n```\n")
    assert OFFLINE_ANSWER in answer
    assert client.messages.calls == 1


def test_the_same_seed_gives_the_same_schedule() -> None:
    first = seeded_schedule(7, 20, 0.3, FAULTS)
    assert first == seeded_schedule(7, 20, 0.3, FAULTS)
    assert first != seeded_schedule(8, 20, 0.3, FAULTS)
    assert set(first) <= {"ok", *FAULTS}
