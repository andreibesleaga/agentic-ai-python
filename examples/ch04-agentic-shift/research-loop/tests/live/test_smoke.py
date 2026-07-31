"""Live smoke tests for the ReAct loop — port of tests/loop.integration.test.ts.

These hit the real Anthropic API and consume tokens. They are excluded by
default via the root pytest marker filter (`-m "not live"`). Run explicitly
with a real key:

    ANTHROPIC_API_KEY=sk-ant-... uv run pytest -m live \
        examples/ch04-agentic-shift/research-loop/tests/live -q
"""

from __future__ import annotations

import asyncio
import os
import re
from collections.abc import Callable
from pathlib import Path

import pytest
from checkpoint import CheckpointStore
from llm import SafeAnthropic
from loop import LoopConfig, run_loop

pytestmark = pytest.mark.live

Runner = Callable[[str, str], str]


@pytest.fixture
def store(tmp_path: Path) -> CheckpointStore:
    """Checkpoints go to a temp dir — never into the repo tree."""
    return CheckpointStore(tmp_path)


@pytest.fixture
def agent(store: CheckpointStore) -> Runner:
    assert os.environ.get("ANTHROPIC_API_KEY"), (
        "ANTHROPIC_API_KEY is not set — live tests require a real API key."
    )
    client = SafeAnthropic()

    def run(thread_id: str, goal: str) -> str:
        return asyncio.run(
            run_loop(
                thread_id, goal, client=client, store=store, config=LoopConfig.from_env()
            )
        )

    return run


# ── golden path ───────────────────────────────────────────────────────────────


def test_returns_a_non_empty_string_for_a_simple_factual_question(agent: Runner) -> None:
    result = agent("int-simple", "What is 2 + 2?")
    assert isinstance(result, str)
    assert result.strip()


def test_returns_a_string_that_mentions_the_answer_for_basic_arithmetic(agent: Runner) -> None:
    result = agent("int-arith", "What is 10 multiplied by 5?")
    assert re.search(r"50|fifty", result, re.IGNORECASE)


def test_saves_a_checkpoint_with_at_least_two_messages_after_completion(
    agent: Runner, store: CheckpointStore
) -> None:
    agent("int-ck", "Name one planet in our solar system.")
    assert len(store.load("int-ck").messages) >= 2


# ── tool-calling flow ─────────────────────────────────────────────────────────


def test_eventually_returns_an_answer_for_a_research_question(agent: Runner) -> None:
    # The model may or may not call web_search for this — either path is valid.
    result = agent("int-research", "Give a one-sentence summary of the ReAct prompting strategy.")
    assert isinstance(result, str)
    assert len(result.strip()) > 10


# ── checkpoint resume ─────────────────────────────────────────────────────────


def test_returns_the_cached_answer_on_a_second_call_without_hitting_the_api(
    agent: Runner, store: CheckpointStore
) -> None:
    thread_id = "int-resume"

    first = agent(thread_id, "What is the capital of France?")
    count_after_first = len(store.load(thread_id).messages)

    # Second call: the session is complete (ends with an assistant turn), so
    # run_loop must return the cached answer without calling the API — the
    # message count therefore stays exactly the same.
    second = agent(thread_id, "What is the capital of France?")

    assert second == first
    assert len(store.load(thread_id).messages) == count_after_first
