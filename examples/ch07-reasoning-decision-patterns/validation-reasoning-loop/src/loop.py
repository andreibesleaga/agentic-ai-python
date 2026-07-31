"""Ch7 §7.11 - the Validation Reasoning Loop.

Five primitives the snippet exposes:
  1. System-1 hypothesis generation (the proposer, in `propose.py`)
  2. System-2 constraint validation (Soft Symbolic Control, §7.6.2)
  3. Meta-cognitive scoring (the §7.8 step-4 gate)
  4. Async tool execution with per-step error capture
  5. Reflection persistence into the Ch6 Experience Buffer

Teaching point: this is the Ch4 ReAct loop with two extra gates bolted in front
of execution. Nothing the model proposes touches a tool until a typed schema, a
symbolic constraint validator, and a numeric quality score have all cleared it -
and every rejection that ends the loop becomes a durable reflection instead of
being thrown away.

Plans are validated with pydantic instead of the TypeScript original's zod: same
"schema gate first, typed rejection reason on failure" contract.
"""

from __future__ import annotations

import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from buffer import ExperienceBuffer
from pydantic import BaseModel, Field, ValidationError


# 1. Typed schemas for plan and step.
class Step(BaseModel):
    id: str
    tool: str
    args: dict[str, Any]
    evidence: list[str] = Field(min_length=1)  # every step must cite evidence


class Plan(BaseModel):
    steps: list[Step] = Field(min_length=1)


@dataclass
class Rejection:
    reason: str
    offending_step_id: str | None = None


def _signature(step: Step) -> str:
    """`tool:{"arg":1}` - the redundant-call key. `separators` reproduces
    JavaScript's `JSON.stringify` spacing exactly, so the signatures a Python and
    a TypeScript run produce are the same string."""
    return f"{step.tool}:{json.dumps(step.args, separators=(',', ':'))}"


# 2. The constraint validator (Soft Symbolic Control, §7.6.2).
#    Returns None if the plan passes; a Rejection if any rule fires.
def validate(plan: Plan, recent: set[str]) -> Rejection | None:
    in_progress = 0
    for s in plan.steps:
        if len(s.evidence) == 0:
            return Rejection(reason="missing-evidence", offending_step_id=s.id)
        if _signature(s) in recent:
            return Rejection(reason="redundant-tool-call", offending_step_id=s.id)
        if s.tool == "execute":
            in_progress += 1
            if in_progress > 1:
                return Rejection(reason="mutual-exclusion-violated", offending_step_id=s.id)
    return None


# 3. Meta-cognitive score: penalise plans that skip required validation steps.
def score(plan: Plan, required: list[str]) -> float:
    if len(required) == 0:
        return 1
    tools = {s.tool for s in plan.steps}
    covered = len([r for r in required if r in tools])
    return covered / len(required)


def _now_ms() -> int:
    """Default wall clock, in epoch milliseconds (JavaScript `Date.now()`).
    Only ever reached through `LoopContext.now`, which tests replace with a
    fixed clock so reflection ids and timestamps are deterministic."""
    return int(time.time() * 1000)


Proposer = Callable[..., Awaitable[Any]]
Dispatcher = Callable[[Step], Awaitable[Any]]


@dataclass
class LoopContext:
    propose: Proposer
    dispatch: Dispatcher
    buffer: ExperienceBuffer
    required: list[str] = field(default_factory=list)
    max_iter: int | None = None
    score_threshold: float | None = None
    now: Callable[[], int] = _now_ms


@dataclass
class LoopResult:
    """The TypeScript original is a discriminated union on `ok`; one dataclass
    with the union's fields optional is the readable Python equivalent. When
    `ok` is True, `plan` and `results` are set; otherwise `error` is set and
    `partial` holds whatever steps had already succeeded."""

    ok: bool
    iterations: int
    plan: Plan | None = None
    results: list[Any] | None = None
    error: Any = None
    partial: list[Any] | None = None


# 4. The loop itself: §7.8 flow - propose -> validate -> score -> execute -> reflect.
async def run_reasoning_loop(goal: str, ctx: LoopContext) -> LoopResult:
    recent: set[str] = set()
    max_iter = ctx.max_iter if ctx.max_iter is not None else 5
    threshold = ctx.score_threshold if ctx.score_threshold is not None else 0.66
    prior: Rejection | None = None

    for i in range(max_iter):
        candidate = await ctx.propose(goal, prior)

        # 4a. Schema gate.
        try:
            plan = Plan.model_validate(candidate)
        except ValidationError:
            prior = Rejection(reason="schema-invalid")
            continue

        # 4b. Soft symbolic constraint gate.
        rejection = validate(plan, recent)
        if rejection is not None:
            prior = rejection
            continue

        # 4c. Meta-cognitive score gate.
        if score(plan, ctx.required) < threshold:
            prior = Rejection(reason="meta-cognitive-score-too-low")
            continue

        # 4d. Validated - execute step-by-step.
        results: list[Any] = []
        for s in plan.steps:
            sig = _signature(s)
            try:
                r = await ctx.dispatch(s)
            except Exception as err:
                # 4e. Reflection on tool failure - write into the Ch6 buffer.
                now = ctx.now()
                ctx.buffer.add(
                    {
                        "id": f"step-fail:{s.id}:{now}",
                        "state": {"goal": goal, "plan": plan.model_dump()},
                        "action": s.tool,
                        "reward": -1,
                        "outcome": "failure",
                        "reflection": f"step {s.id} failed: {err}",
                        "priority": 1.0,
                        "ts": now,
                    }
                )
                return LoopResult(ok=False, error=err, partial=results, iterations=i + 1)
            recent.add(sig)
            results.append(r)
        return LoopResult(ok=True, plan=plan, results=results, iterations=i + 1)

    # 4f. Iteration ceiling exhausted - also write a reflection.
    now = ctx.now()
    last_reason = prior.reason if prior is not None else "unknown"
    ctx.buffer.add(
        {
            "id": f"loop-exhausted:{now}",
            "state": {"goal": goal},
            "action": "loop",
            "reward": -1,
            "outcome": "failure",
            "reflection": f"exhausted {max_iter} iterations; last rejection: {last_reason}",
            "priority": 0.8,
            "ts": now,
        }
    )
    return LoopResult(ok=False, error=prior, iterations=max_iter)
