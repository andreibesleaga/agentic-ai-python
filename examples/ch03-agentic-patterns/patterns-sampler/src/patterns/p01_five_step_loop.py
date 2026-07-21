"""01 - Five-Step Loop (Chapter 3, agentic-shift)

Scenario: a robot vacuum in a 1-D corridor of 5 cells. Cells 1 and 3 are
dirty; the robot starts at cell 0. Every turn runs the full cycle:
  scan  -> local view + position
  think -> the LLM picks ONE action from {left,right,clean,done} as JSON
  act   -> mutate the environment
  learn -> append {action, outcome} to memory, fed into the next prompt
The loop ends when `is_done()` sees no dirty cells. Skip "learn" and the agent
would keep repeating its mistakes - the whole point of the pattern.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Literal

from llm import Llm, LlmRequest, parse_json
from pydantic import BaseModel

from patterns.common import PatternResult, RunOpts, runtime

Action = Literal["left", "right", "clean", "done"]


class ActionModel(BaseModel):
    action: Action


@dataclass
class Env:
    pos: int
    dirty: list[bool]  # dirty[i] is True -> cell i needs cleaning


def scan(env: Env) -> dict:
    """Local, egocentric view the agent scans each turn."""
    return {"pos": env.pos, "hereDirty": env.dirty[env.pos], "size": len(env.dirty)}


def is_done(env: Env) -> bool:
    """No dirty cell remains."""
    return not any(env.dirty)


def apply_action(env: Env, action: Action) -> str:
    """Apply one action, returning a short outcome string for memory. Mutates env."""
    if action == "left":
        env.pos = max(0, env.pos - 1)
        return f"moved to {env.pos}"
    if action == "right":
        env.pos = min(len(env.dirty) - 1, env.pos + 1)
        return f"moved to {env.pos}"
    if action == "clean":
        if env.dirty[env.pos]:
            env.dirty[env.pos] = False
            return f"cleaned {env.pos}"
        return f"nothing to clean at {env.pos}"
    return "declared done"  # action == "done"


# Six-action optimal traversal: right, clean, right, right, clean, done.
SCRIPT: list[str] = [
    '{"action":"right"}',
    '{"action":"clean"}',
    '{"action":"right"}',
    '{"action":"right"}',
    '{"action":"clean"}',
    '{"action":"done"}',
]

SYSTEM = (
    'You control a 1-D robot vacuum. Reply ONLY with JSON {"action":"left|right|clean|done"}. '
    "Clean dirty cells; say done when the corridor is clean."
)


def run(llm: Llm, opts: RunOpts | None = None) -> PatternResult:
    tracer, _clock = runtime(opts)
    env = Env(pos=0, dirty=[False, True, False, True, False])
    memory: list[str] = []
    max_iterations = 10
    iterations = 0

    while not is_done(env) and iterations < max_iterations:
        iterations += 1
        view = scan(env)
        tracer.trace("scan", view)

        user = (
            f"View: {json.dumps(view)}\n"
            f"Memory: {' | '.join(memory) if memory else '(empty)'}"
        )
        res = llm.complete(LlmRequest(system=SYSTEM, user=user, json_mode=True))
        parsed = parse_json(ActionModel, res.text)
        if not parsed.ok:
            tracer.trace("think.error", parsed.error)
            break  # digital common sense: stop loudly rather than loop on junk

        action = parsed.value.action
        tracer.trace("think", {"action": action})

        outcome = apply_action(env, action)
        tracer.trace("act", outcome)

        memory.append(f"{action}->{outcome}")  # learn
        tracer.trace("learn", {"remembered": len(memory)})

        if action == "done":
            break

    clean = is_done(env)
    return PatternResult(
        title="01 - Five-Step Loop",
        summary=f"corridor {'clean' if clean else 'still dirty'} after {iterations} turn(s)",
        lines=tracer.lines,
        calls=iterations,
        data={"env": env, "iterations": iterations, "clean": clean},
    )
