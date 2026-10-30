"""CLI demo: runs the validation reasoning loop end-to-end.

Shows the loop rejecting two plans and accepting the third, then executing each
step and printing the per-step trace. Failures go into the Ch6 Experience Buffer.

Run:
    uv run python examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/src/main.py
    uv run python .../src/main.py "Summarise the Outer Space Treaty in one paragraph."

With no `OPENROUTER_API_KEY` set the scripted proposer runs and the demo is fully
deterministic - no network, no key, always exits 0.
"""

from __future__ import annotations

import asyncio
import json
import random
import sys
import tempfile
from pathlib import Path

from buffer import ExperienceBuffer
from llm import is_live
from loop import LoopContext, run_reasoning_loop
from propose import make_llm_proposer, make_scripted_proposer
from tools import REQUIRED_TOOLS, dispatch

DEFAULT_GOAL = "Draft a one-paragraph briefing about the Vienna Convention."
SEED = 7_011


async def main(argv: list[str]) -> int:
    goal = argv[1] if len(argv) > 1 else DEFAULT_GOAL

    directory = Path(tempfile.mkdtemp(prefix="ch07-loop-"))
    buffer = ExperienceBuffer(64, directory / "buffer.json", rng=random.Random(SEED))

    use_llm = is_live()
    proposer = make_llm_proposer() if use_llm else make_scripted_proposer()
    mode = "OpenRouter LLM" if use_llm else "scripted (no API key)"
    print(f"\nValidation Reasoning Loop - proposer: {mode}\n")
    print(f"Goal: {goal}\n")

    result = await run_reasoning_loop(
        goal,
        LoopContext(
            propose=proposer,
            dispatch=dispatch,
            buffer=buffer,
            required=list(REQUIRED_TOOLS),
        ),
    )

    print(f"Loop iterations: {result.iterations}")
    if result.ok and result.plan is not None and result.results is not None:
        print(f"Plan accepted ({len(result.plan.steps)} steps):")
        for i, s in enumerate(result.plan.steps):
            args = json.dumps(s.args, separators=(",", ":"))
            print(f"  {i + 1}. {s.tool}({args}) - evidence: {', '.join(s.evidence)}")
            print(f"     result: {json.dumps(result.results[i], separators=(',', ':'))}")
    else:
        print(f"Loop failed: {result.error}")

    print(f"\nExperience Buffer reflections written ({buffer.size()}):")
    for e in buffer.list():
        print(f"  - {e.outcome} priority={e.priority:.2f} - {e.reflection or '(no reflection)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv)))
