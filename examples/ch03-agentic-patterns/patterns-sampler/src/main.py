"""ch03 patterns-sampler entry point.

Run every demo:
    uv run python examples/ch03-agentic-patterns/patterns-sampler/src/main.py

Run one demo (e.g. Evaluator-Optimizer):
    uv run python examples/ch03-agentic-patterns/patterns-sampler/src/main.py 06

With no `OPENROUTER_API_KEY` set, every demo runs fully offline against its
own deterministic `MockLlm` script and always exits 0.
"""

from __future__ import annotations

import asyncio
import inspect
import sys
from importlib import import_module

from llm import make_llm

DEMOS = [
    ("01", "patterns.p01_five_step_loop"),
    ("02", "patterns.p02_reflection"),
    ("03", "patterns.p03_tool_use"),
    ("04", "patterns.p04_planning_dag"),
    ("05", "patterns.p05_supervisor_team"),
    ("06", "patterns.p06_evaluator_optimizer"),
    ("07", "patterns.p07_dynamic_routing"),
    ("08", "patterns.p08_handoff_swarm"),
]


def _run_one(number: str, module_name: str) -> None:
    module = import_module(module_name)
    llm = make_llm(list(module.SCRIPT))
    label = module_name.rsplit(".", 1)[-1]
    mode = "live" if llm.live else "mock"
    print(f"\n=== {number} - {label} ({mode}) ===")
    result = module.run(llm)
    if inspect.isawaitable(result):
        result = asyncio.run(result)
    print(f"--- {result.title}: {result.summary}")


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        wanted = argv[1].zfill(2)
        matches = [(n, m) for n, m in DEMOS if n == wanted]
        if not matches:
            known = ", ".join(n for n, _ in DEMOS)
            print(f"unknown demo {argv[1]!r}; expected one of: {known}")
            return 1
        for number, module_name in matches:
            _run_one(number, module_name)
        return 0

    for number, module_name in DEMOS:
        _run_one(number, module_name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
