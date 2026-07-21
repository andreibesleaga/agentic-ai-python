"""04 - Planning / plan-as-DAG

Scenario: a one-page Lisbon trip brief. A planner LLM emits steps with deps -
A flights, B hotel, C weather (all independent) -> D itinerary (deps A,B,C). A
ready-set scheduler runs the independent branch concurrently
(`asyncio.gather`). C returns a storm warning, so `should_replan` fires and the
planner swaps the outdoor day for museums - exactly ONE replan round, then the
plan completes. The lesson: run independent work concurrently, but don't cling
to a stale plan.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Literal

from llm import Llm, LlmRequest, parse_json
from pydantic import BaseModel

from patterns.common import PatternResult, RunOpts, runtime

StepKind = Literal["flights", "hotel", "weather", "itinerary-outdoor", "itinerary-museum"]

_OBSERVATIONS: dict[StepKind, str] = {
    "flights": "TAP TP1234, 320 EUR round-trip",
    "hotel": "Hotel Baixa, 95 EUR/night",
    "weather": "STORM warning: heavy rain Tuesday",
    "itinerary-outdoor": "Belem riverside walk + Sao Jorge viewpoints (outdoor)",
    "itinerary-museum": "Gulbenkian + National Tile Museum (indoor)",
}


class PlanStepModel(BaseModel):
    id: str
    deps: list[str]
    kind: StepKind


class PlanModel(BaseModel):
    steps: list[PlanStepModel]


@dataclass
class PlanStep:
    id: str
    deps: list[str]
    kind: StepKind


def act(kind: StepKind) -> str:
    """Simulated data source - deterministic, no LLM. C injects a storm."""
    return _OBSERVATIONS[kind]


def ready_set(steps: list[PlanStep], done: set[str]) -> list[PlanStep]:
    """Steps whose deps are all satisfied and which have not run yet. Pure."""
    return [s for s in steps if s.id not in done and all(d in done for d in s.deps)]


def should_replan(observation: str) -> bool:
    """A surprising observation that invalidates the current plan. Pure."""
    return "storm" in observation.lower()


SCRIPT: list[str] = [
    # initial plan: outdoor itinerary depends on A,B,C
    '{"steps":[{"id":"A","deps":[],"kind":"flights"},{"id":"B","deps":[],"kind":"hotel"},'
    '{"id":"C","deps":[],"kind":"weather"},'
    '{"id":"D","deps":["A","B","C"],"kind":"itinerary-outdoor"}]}',
    # replan after the storm: swap the outdoor day for museums
    '{"steps":[{"id":"A","deps":[],"kind":"flights"},{"id":"B","deps":[],"kind":"hotel"},'
    '{"id":"C","deps":[],"kind":"weather"},'
    '{"id":"D","deps":["A","B","C"],"kind":"itinerary-museum"}]}',
]

PLANNER_SYSTEM = (
    "You are a trip planner. Emit a DAG of steps as JSON "
    '{"steps":[{"id,deps,kind}]}. kinds: flights, hotel, weather, itinerary-outdoor, '
    "itinerary-museum. The itinerary depends on flights, hotel and weather. If the "
    "weather is bad, prefer an indoor (museum) itinerary."
)


def _plan(llm: Llm, user: str) -> list[PlanStep]:
    res = llm.complete(LlmRequest(system=PLANNER_SYSTEM, user=user, json_mode=True))
    parsed = parse_json(PlanModel, res.text)
    if not parsed.ok:
        raise RuntimeError(f"planner returned bad plan: {parsed.error}")
    return [PlanStep(id=s.id, deps=s.deps, kind=s.kind) for s in parsed.value.steps]


async def _act_async(step: PlanStep) -> tuple[PlanStep, str]:
    return step, act(step.kind)


async def run(llm: Llm, opts: RunOpts | None = None) -> PatternResult:
    tracer, _clock = runtime(opts)
    steps = _plan(llm, "Plan a 1-page Lisbon trip brief.")
    tracer.trace("plan", ", ".join(f"{s.id}({s.kind})" for s in steps))

    done: dict[str, str] = {}
    order: list[str] = []
    replans = 0
    llm_calls = 1

    while len(done) < len(steps):
        ready = ready_set(steps, set(done.keys()))
        if not ready:
            break  # dependency deadlock guard
        tracer.trace("schedule", {"ready": [s.id for s in ready]})

        results = await asyncio.gather(*(_act_async(s) for s in ready))

        replanned = False
        for step, observation in results:
            done[step.id] = observation
            order.append(step.id)
            tracer.trace(f"run {step.id}", observation)

            if should_replan(observation) and replans == 0:
                replans += 1
                replanned = True
                tracer.trace("replan", "storm detected -> revise itinerary")
                steps = _plan(
                    llm,
                    f"Observed: {observation}. Revise the itinerary step to be indoor. "
                    "Keep A,B,C as done.",
                )
                llm_calls += 1
                break  # recompute ready set against the revised plan
        if replanned:
            continue

    return PatternResult(
        title="04 - Planning / plan-as-DAG",
        summary=f"completed {len(order)} steps with {replans} replan(s)",
        lines=tracer.lines,
        calls=llm_calls,
        data={"order": order, "replans": replans, "done": done},
    )
