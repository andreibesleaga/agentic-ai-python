"""07 - Dynamic Routing

Scenario: a batch of three tasks of different difficulty - "2+2?" (trivial),
"summarise this paragraph" (standard), "prove sqrt(2) is irrational" (hard). A
cheap classifier LLM labels each task's difficulty as JSON; a route map sends
trivial->flash-lite, standard->flash, hard->gemini-2.5-pro; each task then
runs on its routed model. A per-task table reports difficulty, model, latency
(measured with an INJECTED clock) and a token estimate - making the "the
router must be faster than it saves" point concrete.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from llm import Llm, LlmRequest, models, parse_json
from pydantic import BaseModel

from patterns.common import PatternResult, RunOpts, runtime

Difficulty = Literal["trivial", "standard", "hard"]


class ClassModel(BaseModel):
    difficulty: Difficulty


def route_for(difficulty: Difficulty) -> str:
    """The static route map: difficulty -> model tier. Pure."""
    if difficulty == "trivial":
        return models.small
    if difficulty == "standard":
        return models.default
    return models.frontier


@dataclass
class Row:
    task: str
    difficulty: Difficulty
    model: str
    latency: float
    tokens: int


TASKS = [
    "2+2?",
    "Summarise this paragraph: quality in agentic systems lives in the workflow "
    "around the model, not the model alone.",
    "Prove that the square root of 2 is irrational.",
]

SCRIPT: list[str] = [
    '{"difficulty":"trivial"}',
    "4",
    '{"difficulty":"standard"}',
    "Agentic quality comes from the workflow around the model, not the model by itself.",
    '{"difficulty":"hard"}',
    "Assume sqrt2 = a/b in lowest terms; then a^2 = 2b^2, so a is even (a=2k); then "
    "b^2 = 2k^2, so b is even too - contradicting lowest terms. Hence sqrt2 is irrational.",
]

CLASSIFIER_SYSTEM = (
    'You are a fast difficulty classifier. Reply ONLY JSON {"difficulty":"trivial|standard|hard"}.'
)
SOLVER_SYSTEM = "Answer the task as directly as possible."


def run(llm: Llm, opts: RunOpts | None = None) -> PatternResult:
    tracer, clock = runtime(opts)
    rows: list[Row] = []
    calls = 0

    for task in TASKS:
        # cheap classifier at the door
        cls = llm.complete(
            LlmRequest(system=CLASSIFIER_SYSTEM, user=task, model=models.small, json_mode=True)
        )
        calls += 1
        parsed = parse_json(ClassModel, cls.text)
        if not parsed.ok:
            raise RuntimeError(f"classifier: {parsed.error}")
        difficulty = parsed.value.difficulty
        model = route_for(difficulty)
        tracer.trace("route", {"task": task[:24], "difficulty": difficulty, "model": model})

        # run on the routed model, timing with the injected clock
        t0 = clock()
        ans = llm.complete(LlmRequest(system=SOLVER_SYSTEM, user=task, model=model))
        t1 = clock()
        calls += 1
        tokens = ans.prompt_tokens + ans.completion_tokens
        rows.append(
            Row(task=task, difficulty=difficulty, model=model, latency=t1 - t0, tokens=tokens)
        )
        tracer.trace(
            "answer", {"model": model, "latency": t1 - t0, "tokens": tokens, "text": ans.text[:40]}
        )

    # print the batch report table
    tracer.trace("report", "difficulty | model | latency | tokens")
    for row in rows:
        tracer.trace("row", f"{row.difficulty:<8} | {row.model} | {row.latency} | {row.tokens}")

    return PatternResult(
        title="07 - Dynamic Routing",
        summary=f"routed {len(rows)} tasks across {len({r.model for r in rows})} model tiers",
        lines=tracer.lines,
        calls=calls,
        data={"rows": rows},
    )
