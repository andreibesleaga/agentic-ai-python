"""Live smoke test: one real OpenRouter call through the plan proposer.

Excluded by default via the root pytest marker filter (`-m "not live"`). Run
explicitly with a real key:
    OPENROUTER_API_KEY=... uv run pytest -m live \
        examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/tests/live
"""

from __future__ import annotations

import asyncio
import random
import tempfile
from pathlib import Path

import llm
import pytest
from buffer import ExperienceBuffer
from loop import LoopContext, run_reasoning_loop
from propose import make_llm_proposer
from tools import REQUIRED_TOOLS, dispatch

pytestmark = pytest.mark.live

GOAL = "Draft a one-paragraph briefing about the Vienna Convention."


def test_llm_proposer_returns_a_plan_shaped_object() -> None:
    assert llm.is_live(), "OPENROUTER_API_KEY must be set for live smoke tests"
    candidate = asyncio.run(make_llm_proposer()(GOAL))
    assert isinstance(candidate, dict)
    assert "steps" in candidate  # shape only - model quality is not asserted


def test_loop_runs_end_to_end_against_a_live_proposer() -> None:
    assert llm.is_live(), "OPENROUTER_API_KEY must be set for live smoke tests"
    directory = Path(tempfile.mkdtemp(prefix="ch07-live-"))
    buffer = ExperienceBuffer(32, directory / "buffer.json", rng=random.Random(11))
    result = asyncio.run(
        run_reasoning_loop(
            GOAL,
            LoopContext(
                propose=make_llm_proposer(),
                dispatch=dispatch,
                buffer=buffer,
                required=list(REQUIRED_TOOLS),
            ),
        )
    )
    # Either outcome is legitimate live: what must hold is that the loop
    # terminated inside its ceiling and, if it failed, said why in the buffer.
    assert 1 <= result.iterations <= 5
    if not result.ok:
        assert buffer.size() >= 1
