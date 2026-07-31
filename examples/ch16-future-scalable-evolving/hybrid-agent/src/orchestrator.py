"""Ch16 §16.7.4 — the hybrid orchestrator loop.

The shape is the manuscript skeleton, with one addition: §16.7.1 acceptance
criterion (d) — "on exhaustion, write a reflection to the §6.4 Experience
Buffer" — is realised by calling :func:`write_reflection` before returning the
exhaustion result.

Everything the loop touches arrives through :class:`HybridContext`: the
planner, the sandbox and the MCP client are all injected, so the loop itself
is pure control flow and the tests need no monkeypatching.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from config import DEFAULT_MAX_ITER, DEFAULT_REFLECTIONS_PATH, DEFAULT_TOKEN_BUDGET
from llm import LlmClient
from mcp_client import McpClient
from reflection import write_reflection
from sandbox import AgentSandbox
from schemas import Plan, safe_parse_plan

BUDGET_EXHAUSTED = "budget-exhausted"
ITERATION_CAP = "iteration-cap"


@dataclass(frozen=True)
class HybridResult:
    """The typed outcome of one run.

    ``reason`` is ``None`` on success and one of ``budget-exhausted`` /
    ``iteration-cap`` on failure.
    """

    ok: bool
    trace: list[Any]
    iterations: int
    total_tokens: int
    reason: str | None = None


@dataclass
class HybridContext:
    """The collaborators and the caps for one run."""

    llm: LlmClient
    sandbox: AgentSandbox
    mcp: McpClient
    budget_tokens: int = DEFAULT_TOKEN_BUDGET
    max_iter: int = DEFAULT_MAX_ITER
    reflections_path: str = DEFAULT_REFLECTIONS_PATH


def run_hybrid_agent(goal: str, ctx: HybridContext) -> HybridResult:
    """Plan, dispatch, repeat — until a plan executes or a cap is hit."""
    trace: list[Any] = []
    spent = 0
    iterations = 0

    for index in range(ctx.max_iter):
        iterations = index + 1
        if spent >= ctx.budget_tokens:
            return _exhausted(goal, BUDGET_EXHAUSTED, trace, iterations, spent, ctx)

        proposal = ctx.llm.propose(goal, trace)
        spent += proposal.tokens_used

        plan = safe_parse_plan(proposal.candidate)
        if plan is None:
            trace.append({"rejected": "schema"})
            continue

        executed, step_tokens = _execute_plan(plan, ctx, trace)
        spent += step_tokens
        if executed > 0:
            return HybridResult(ok=True, trace=trace, iterations=iterations, total_tokens=spent)

    return _exhausted(goal, ITERATION_CAP, trace, iterations, spent, ctx)


def _execute_plan(plan: Plan, ctx: HybridContext, trace: list[Any]) -> tuple[int, int]:
    """Dispatch every step, appending to ``trace``.

    Returns ``(steps executed, tokens spent)``. A step whose shape does not
    match its own ``kind`` (a ``tool`` step with no tool name, say) is rejected
    into the trace and executes nothing — the sandbox and the MCP server only
    ever see well-formed work.
    """
    executed = 0
    tokens = 0

    for step in plan.steps:
        if step.kind == "exec" and step.command:
            result = ctx.sandbox.exec(step.command)
            tokens += result.tokens_used
            trace.append({"exec": step.command, "result": asdict(result)})
            executed += 1
        elif step.kind == "tool" and step.tool:
            tool_result = ctx.mcp.call_tool(step.tool, step.args or {})
            trace.append({"tool": step.tool, "args": step.args or {}, "result": tool_result})
            executed += 1
        else:
            trace.append({"rejected": "step-shape", "step": step.model_dump()})

    return executed, tokens


def _exhausted(
    goal: str,
    reason: str,
    trace: list[Any],
    iterations: int,
    spent: int,
    ctx: HybridContext,
) -> HybridResult:
    """§16.7.1 (d): every exhaustion path leaves a reflection behind."""
    write_reflection(
        ctx.reflections_path,
        goal=goal,
        reason=reason,
        iterations=iterations,
        trace=trace,
    )
    return HybridResult(
        ok=False, trace=trace, iterations=iterations, total_tokens=spent, reason=reason
    )
