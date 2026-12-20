"""Fault-injection measurements for two examples. Writes results/<date>.md.

Run from the repository root:

    uv run python scripts/measure.py

Each example is measured in its own child process (its module names, such as
`llm` and `loop`, repeat across examples). The child runs the example's loop with
the example's fault stub (tests/fault_stub.py): no network, no API key. Rows are
a baseline, each fault as a single fault on the first call, and a seeded mix
(rate 0.3, all faults). 50 runs per row, seeds 1 to 50. Recovery numbers are
deterministic; only the run time varies.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Awaitable, Callable
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = {
    "research-loop": ROOT / "examples/ch04-agentic-shift/research-loop",
    "validation-reasoning-loop": (
        ROOT / "examples/ch07-reasoning-decision-patterns/validation-reasoning-loop"
    ),
}
RUNS = 50
MIX_RATE = 0.3
MIX_LENGTH = 20
COMMAND = "uv run python scripts/measure.py"

# One run takes a schedule and returns (finished with an answer, model calls).
Run = Callable[[list[str], Path], Awaitable[tuple[bool, int]]]


def _research_loop_run() -> Run:
    import tools
    from checkpoint import CheckpointStore
    from fault_stub import FaultClient
    from llm import DEFAULT_MODEL, SafeAnthropic
    from loop import LoopConfig, run_loop

    tools.SEARCH_LATENCY_SECONDS = 0  # the stand-in search only waits to look real

    async def run(schedule: list[str], work: Path) -> tuple[bool, int]:
        client = FaultClient(schedule)
        try:
            answer = await run_loop(
                "measure",
                "Any question",
                client=SafeAnthropic(client=client),
                store=CheckpointStore(work),
                config=LoopConfig(model=DEFAULT_MODEL),
                log=lambda tag, body: None,
            )
        except Exception:
            return False, client.messages.calls
        return bool(answer.strip()), client.messages.calls

    return run


def _validation_loop_run() -> Run:
    import random

    import httpx
    from buffer import ExperienceBuffer
    from fault_stub import FaultEndpoint
    from loop import LoopContext, run_reasoning_loop
    from propose import make_llm_proposer
    from tools import REQUIRED_TOOLS, dispatch

    async def run(schedule: list[str], work: Path) -> tuple[bool, int]:
        endpoint = FaultEndpoint(schedule)

        async def post(self: Any, url: str, *args: Any, **kwargs: Any) -> httpx.Response:
            return await endpoint.post(url, *args, **kwargs)

        original = httpx.AsyncClient.post
        httpx.AsyncClient.post = post  # type: ignore[method-assign,assignment]
        try:
            result = await run_reasoning_loop(
                "measure",
                LoopContext(
                    propose=make_llm_proposer(api_key="placeholder", model="some/model"),
                    dispatch=dispatch,
                    buffer=ExperienceBuffer(32, work / "b.json", rng=random.Random(11)),
                    required=list(REQUIRED_TOOLS),
                    now=lambda: 1_700_000_000_000,
                ),
            )
        finally:
            httpx.AsyncClient.post = original  # type: ignore[method-assign]
        return result.ok, endpoint.calls

    return run


RUNNERS: dict[str, Callable[[], Run]] = {
    "research-loop": _research_loop_run,
    "validation-reasoning-loop": _validation_loop_run,
}


async def _one(run: Run, schedule: list[str], work: Path) -> tuple[bool, int]:
    return await run(schedule, work)


def child(name: str) -> None:
    """Measure one example and print its rows as JSON on stdout."""
    base = EXAMPLES[name]
    sys.path[:0] = [str(base / "tests"), str(base / "src")]
    from fault_stub import FAULTS, seeded_schedule

    run = RUNNERS[name]()
    rows: list[dict[str, Any]] = []
    def mixed(seed: int) -> list[str]:
        return seeded_schedule(seed, MIX_LENGTH, MIX_RATE, FAULTS)

    cases: list[tuple[str, Callable[[int], list[str]]]] = [("none", lambda seed: [])]
    cases += [(fault, lambda seed, f=fault: [f]) for fault in FAULTS]  # type: ignore[misc]
    cases.append(("mixed 30 %", mixed))

    for label, schedule_for in cases:
        finished, calls, millis = 0, [], []
        for seed in range(1, RUNS + 1):
            with tempfile.TemporaryDirectory() as work:
                start = time.perf_counter()
                ok, n = asyncio.run(_one(run, schedule_for(seed), Path(work)))
                millis.append((time.perf_counter() - start) * 1000)
            finished += ok
            calls.append(n)
        rows.append(
            {
                "example": name,
                "fault": label,
                "runs": RUNS,
                "finished": finished,
                "calls": statistics.mean(calls),
                "ms": statistics.median(millis),
            }
        )
    print(json.dumps(rows))


def render(rows: list[dict[str, Any]], day: str) -> str:
    lines = [
        "# Fault-injection measurements",
        "",
        f"As of {day}. Seeded runs with the fault stub; no network, no API key. "
        f"Command: `{COMMAND}`.",
        "Run times are indicative: one laptop, not under fixed measurement conditions.",
        "",
        "| Example | Fault | Runs | Finished with an answer | Model calls per run (mean) "
        "| Run time per run, ms (median) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        lines.append(
            f"| {r['example']} | {r['fault']} | {r['runs']} | {r['finished']} | "
            f"{r['calls']:.2f} | {r['ms']:.1f} |"
        )
    lines += [
        "",
        '"Finished with an answer" counts runs that ended with a normal result whose answer '
        "text is not empty after trimming. A cut-off (truncated) text still counts; an empty "
        "string does not, and neither does a run that raised an error.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--child", choices=sorted(EXAMPLES), help="internal: measure one example")
    parser.add_argument("--date", default=date.today().isoformat())
    args = parser.parse_args()
    if args.child:
        child(args.child)
        return

    rows: list[dict[str, Any]] = []
    for name in EXAMPLES:
        out = subprocess.run(
            [sys.executable, __file__, "--child", name],
            check=True,
            capture_output=True,
            text=True,
        )
        rows += json.loads(out.stdout.strip().splitlines()[-1])
    target = ROOT / "results" / f"{args.date}.md"
    target.parent.mkdir(exist_ok=True)
    target.write_text(render(rows, args.date), encoding="utf-8")
    print(f"wrote {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
