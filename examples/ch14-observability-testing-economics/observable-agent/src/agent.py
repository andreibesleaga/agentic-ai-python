"""Ch14 §14.9 — the simplest observable autonomous agent.

Direct port of the TypeScript `src/agent.ts`.

ReAct loop + three hard guardrails + a circuit breaker at 75 % budget + a
Verifier Agent gate, with OTel spans at every level and `FINAL:` as the stop
condition. The whole teaching point sits in the first fifteen lines of the
loop body: the guards run *before* the model call, they are checked every
iteration, and they are not overridable by anything the model says.

Two structural notes on the port:

  - The TypeScript version is `async`; this one is synchronous. There is no
    concurrency in the loop (each iteration depends on the previous one), the
    `openai` SDK is synchronous by default, and a sync port keeps the guard
    arithmetic — the part worth reading — undiluted.
  - `now` is injectable and defaults to a **monotonic** millisecond clock, not
    a wall clock. Tests pass a synthetic `now` so no assertion in this project
    ever depends on real elapsed time.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from config import (
    DEGRADE_AT,
    MAX_ITERATIONS,
    MAX_TOKENS,
    MAX_WALL_CLOCK_MS,
    PRIMARY_MODEL,
    SMALL_MODEL,
)
from instrument import Span, get_tracer, set_error, set_ok
from llm import AgentClient, ChatMessage, make_agent_client
from result import Result
from verifier import VerifierClient, verify

Clock = Callable[[], float]


def monotonic_ms() -> float:
    """Production clock: monotonic milliseconds, never the wall clock."""
    return time.monotonic() * 1000.0


def run_agent(
    goal: str,
    client: AgentClient | None = None,
    verifier_client: VerifierClient | None = None,
    now: Clock | None = None,
) -> Result:
    """Run `goal` to a typed :class:`Result`. Never raises on a model failure."""
    client = client if client is not None else make_agent_client()
    now = now if now is not None else monotonic_ms
    tracer = get_tracer("agent")

    with tracer.start_as_current_span("agent.execute") as root:
        root.set_attribute("agent.goal_length", len(goal))
        started = now()
        total_tokens = 0
        model = PRIMARY_MODEL
        messages: list[ChatMessage] = [{"role": "user", "content": goal}]

        for iteration in range(MAX_ITERATIONS):
            # Hard guards — deterministic, non-overridable per §14.9.1 acceptance (b).
            if total_tokens >= MAX_TOKENS:
                return _terminate(root, iteration, total_tokens, "budget-exhausted")
            if now() - started > MAX_WALL_CLOCK_MS:
                return _terminate(root, iteration, total_tokens, "wall-clock-exceeded")

            # Circuit breaker: degrade to the small model at 75 % of budget per
            # §14.9.1 (c). One-way — once degraded, the run stays degraded.
            if total_tokens / MAX_TOKENS >= DEGRADE_AT and model == PRIMARY_MODEL:
                model = SMALL_MODEL
                root.add_event(
                    "circuit-breaker.degrade",
                    {
                        "from": PRIMARY_MODEL,
                        "to": SMALL_MODEL,
                        "totalTokens": total_tokens,
                    },
                )

            with tracer.start_as_current_span("agent.plan") as plan_span:
                plan_span.set_attribute("agent.iteration", iteration)
                plan_span.set_attribute("gen_ai.system", "openrouter")
                plan_span.set_attribute("gen_ai.operation.name", "chat")
                plan_span.set_attribute("gen_ai.request.model", model)

                response = client.chat.completions.create(
                    model=model, max_tokens=1024, messages=messages
                )
                usage = response.usage
                if usage:
                    plan_span.set_attribute(
                        "gen_ai.usage.input_tokens", usage.prompt_tokens
                    )
                    plan_span.set_attribute(
                        "gen_ai.usage.output_tokens", usage.completion_tokens
                    )
                    total_tokens += usage.prompt_tokens + usage.completion_tokens
                text = response.choices[0].message.content or "" if response.choices else ""

            messages.append({"role": "assistant", "content": text})

            if "FINAL:" in text:
                candidate = text.split("FINAL:", 1)[1].strip()
                verdict = verify(goal, candidate, verifier_client)
                root.set_attribute("agent.decision", "final_answer")
                if not verdict.pass_:
                    set_error(root, "verifier-rejected")
                    return Result(
                        ok=False,
                        reason=f"verifier-rejected: {verdict.reason}",
                        iterations=iteration + 1,
                        total_tokens=total_tokens,
                    )
                set_ok(root)
                return Result(
                    ok=True,
                    output=candidate,
                    iterations=iteration + 1,
                    total_tokens=total_tokens,
                )

            # No FINAL yet → loop. A real implementation would dispatch tools here.
            messages.append(
                {"role": "user", "content": "Continue. End with FINAL: <answer>."}
            )

        return _terminate(root, MAX_ITERATIONS, total_tokens, "iteration-cap")


def _terminate(span: Span, iterations: int, tokens: int, reason: str) -> Result:
    """Every guardrail trip exits here: error status on the span, typed Result out."""
    set_error(span, reason)
    return Result(ok=False, reason=reason, iterations=iterations, total_tokens=tokens)
