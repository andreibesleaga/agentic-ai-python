"""Live smoke tests: one real OpenRouter call per pattern.

Excluded by default via the root pytest marker filter (`-m "not live"`). Run
explicitly with a real key:
    OPENROUTER_API_KEY=... uv run pytest -m live \
        examples/ch03-agentic-patterns/patterns-sampler/tests/live
"""

from __future__ import annotations

import asyncio
import inspect

import pytest
from llm import make_llm
from patterns import p01_five_step_loop as p01
from patterns import p02_reflection as p02
from patterns import p03_tool_use as p03
from patterns import p04_planning_dag as p04
from patterns import p05_supervisor_team as p05
from patterns import p06_evaluator_optimizer as p06
from patterns import p07_dynamic_routing as p07
from patterns import p08_handoff_swarm as p08

pytestmark = pytest.mark.live

MODULES = [p01, p02, p03, p04, p05, p06, p07, p08]
IDS = [m.__name__.rsplit(".", 1)[-1] for m in MODULES]


@pytest.mark.parametrize("module", MODULES, ids=IDS)
def test_pattern_runs_live_once(module) -> None:  # noqa: ANN001
    llm = make_llm(list(module.SCRIPT))
    assert llm.live, "OPENROUTER_API_KEY must be set for live smoke tests"
    result = module.run(llm)
    if inspect.isawaitable(result):
        result = asyncio.run(result)
    assert result.summary  # shape-only: non-empty text
    assert result.calls > 0  # at least one real LLM call happened
