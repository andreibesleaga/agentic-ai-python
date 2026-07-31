"""Port of the TypeScript `src/loop.test.ts`, case for case.

Acceptance criteria from §7.11.1 Table 7-4:
  (a) Every plan passes through the validator before any tool fires.
  (b) Failed validation forces a re-proposal up to a deterministic iteration cap.
  (c) Each step records evidence citations consulted.
  (d) Rejections and reflections persist into the (vendored) Chapter 6 Experience Buffer.

Every buffer is built with a seeded RNG and every loop with a fixed clock, so
nothing here reads the wall clock or draws unseeded randomness.
"""

from __future__ import annotations

import asyncio
import random
import tempfile
from pathlib import Path
from typing import Any

import pytest
from buffer import ExperienceBuffer
from loop import LoopContext, Plan, Rejection, Step, run_reasoning_loop, score, validate
from propose import make_scripted_proposer
from tools import REQUIRED_TOOLS, dispatch

FIXED_NOW = 1_700_000_000_000


def fixed_now() -> int:
    return FIXED_NOW


def make_buffer(prefix: str = "ch07-test-", name: str = "buffer.json") -> ExperienceBuffer:
    directory = Path(tempfile.mkdtemp(prefix=prefix))
    return ExperienceBuffer(32, directory / name, rng=random.Random(11))


@pytest.fixture
def buffer() -> ExperienceBuffer:
    return make_buffer()


def test_a_the_validator_gates_every_step_before_any_tool_fires(
    buffer: ExperienceBuffer,
) -> None:
    dispatched: list[str] = []
    scripted = make_scripted_proposer()  # returns invalid -> low-score -> valid

    async def recording_dispatch(s: Step) -> Any:
        dispatched.append(s.tool)
        return await dispatch(s)

    result = asyncio.run(
        run_reasoning_loop(
            "test goal",
            LoopContext(
                propose=scripted,
                dispatch=recording_dispatch,
                buffer=buffer,
                required=list(REQUIRED_TOOLS),
                now=fixed_now,
            ),
        )
    )
    # First two scripted plans must be rejected before any tool runs.
    # Only the third (valid) plan's tools should appear in `dispatched`.
    assert result.ok is True
    assert result.plan is not None
    assert dispatched == [s.tool for s in result.plan.steps]
    print("  (a) no tools fired until a plan cleared the validator")


def test_b_failed_validation_re_proposes_bounded_by_max_iter(buffer: ExperienceBuffer) -> None:
    result = asyncio.run(
        run_reasoning_loop(
            "test goal",
            LoopContext(
                propose=make_scripted_proposer(),
                dispatch=dispatch,
                buffer=buffer,
                required=list(REQUIRED_TOOLS),
                max_iter=5,
                now=fixed_now,
            ),
        )
    )
    assert result.ok is True
    # Scripted proposer takes 3 iterations to converge (invalid -> low-score -> valid).
    assert result.iterations == 3

    # With max_iter=2 the loop should give up before reaching the valid plan.
    buffer2 = make_buffer(name="b.json")
    result2 = asyncio.run(
        run_reasoning_loop(
            "test goal",
            LoopContext(
                propose=make_scripted_proposer(),
                dispatch=dispatch,
                buffer=buffer2,
                required=list(REQUIRED_TOOLS),
                max_iter=2,
                now=fixed_now,
            ),
        )
    )
    assert result2.ok is False
    assert result2.iterations == 2
    print("  (b) loop re-proposes on rejection and bounds at max_iter")


def test_c_every_step_records_evidence_citations(buffer: ExperienceBuffer) -> None:
    result = asyncio.run(
        run_reasoning_loop(
            "test goal",
            LoopContext(
                propose=make_scripted_proposer(),
                dispatch=dispatch,
                buffer=buffer,
                required=list(REQUIRED_TOOLS),
                now=fixed_now,
            ),
        )
    )
    assert result.ok is True
    assert result.plan is not None
    for step in result.plan.steps:
        assert len(step.evidence) >= 1
    print("  (c) every executed step has >= 1 evidence citation")


def test_d_rejections_and_reflections_persist_into_the_ch6_buffer(
    buffer: ExperienceBuffer,
) -> None:
    # Force a step-level failure with the "boom" tool.
    async def proposer(goal: str, prior: Rejection | None = None) -> Any:
        return {
            "steps": [
                {"id": "s1", "tool": "search", "args": {"q": "x"}, "evidence": ["doc-A"]},
                {"id": "s2", "tool": "validate-evidence", "args": {}, "evidence": ["doc-A"]},
                {"id": "s3", "tool": "boom", "args": {}, "evidence": ["doc-A"]},
            ]
        }

    result = asyncio.run(
        run_reasoning_loop(
            "test goal",
            LoopContext(
                propose=proposer,
                dispatch=dispatch,
                buffer=buffer,
                required=list(REQUIRED_TOOLS),
                now=fixed_now,
            ),
        )
    )
    assert result.ok is False

    reflections = buffer.list()
    assert len(reflections) >= 1
    step_failure = next((e for e in reflections if e.action == "boom"), None)
    assert step_failure is not None
    assert step_failure.reflection is not None
    assert "intentional failure" in step_failure.reflection
    assert step_failure.priority == 1.0
    print("  (d) step failure produced a reflection in the Ch6 buffer")

    # Also verify iteration-ceiling failures get written.
    buffer3 = make_buffer(name="c.json")

    async def bad_proposer(goal: str, prior: Rejection | None = None) -> Any:
        return {"steps": [{"id": "x", "tool": "draft", "args": {}, "evidence": []}]}

    asyncio.run(
        run_reasoning_loop(
            "test goal",
            LoopContext(
                propose=bad_proposer,
                dispatch=dispatch,
                buffer=buffer3,
                required=list(REQUIRED_TOOLS),
                max_iter=2,
                now=fixed_now,
            ),
        )
    )
    exhausted = next((e for e in buffer3.list() if e.action == "loop"), None)
    assert exhausted is not None
    assert exhausted.reflection is not None
    assert "exhausted" in exhausted.reflection
    print("  (d) iteration-ceiling failure also produced a reflection")


def test_validate_detects_missing_evidence_redundant_call_mutual_exclusion() -> None:
    seen: set[str] = set()
    # missing-evidence. `model_construct` skips validation, mirroring the
    # TypeScript test's `as Step` cast past the schema gate.
    a = Plan.model_construct(steps=[Step.model_construct(id="a", tool="t", args={}, evidence=[])])
    rejection_a = validate(a, seen)
    assert rejection_a is not None
    assert rejection_a.reason == "missing-evidence"

    # redundant-call. The literal signature also pins the JSON separator choice.
    seen.add('t:{"x":1}')
    b = Plan(steps=[Step(id="b", tool="t", args={"x": 1}, evidence=["e"])])
    rejection_b = validate(b, seen)
    assert rejection_b is not None
    assert rejection_b.reason == "redundant-tool-call"

    # mutual-exclusion (two execute steps)
    c = Plan(
        steps=[
            Step(id="c1", tool="execute", args={"target": "a"}, evidence=["e"]),
            Step(id="c2", tool="execute", args={"target": "b"}, evidence=["e"]),
        ]
    )
    rejection_c = validate(c, set())
    assert rejection_c is not None
    assert rejection_c.reason == "mutual-exclusion-violated"
    print("  validator catches all three rule classes")


def test_score_requires_required_tool_coverage() -> None:
    plan = Plan(
        steps=[
            Step(id="a", tool="search", args={}, evidence=["e"]),
            Step(id="b", tool="draft", args={}, evidence=["e"]),
        ]
    )
    assert score(plan, ["search"]) == 1
    assert score(plan, ["search", "validate-evidence"]) == 0.5
    assert score(plan, []) == 1
    print("  scorer reflects required-tool coverage")
