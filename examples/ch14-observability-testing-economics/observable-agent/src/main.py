#!/usr/bin/env python3
"""Ch14 §14.9 — CLI entry point. Port of the TypeScript `src/index.ts`.

    uv run python examples/ch14-observability-testing-economics/observable-agent/src/main.py
    uv run python .../src/main.py "List three primes under 20. End with FINAL: <list>."

Exit code mirrors the TypeScript original: 0 when the Result is ok, 1 when a
guardrail tripped or the verifier rejected, 99 on an unexpected error.

Tracing is initialised first, before any client is constructed — the same
ordering the TypeScript `index.ts` enforces by importing `./instrument.ts`
ahead of everything else.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent import run_agent  # noqa: E402
from instrument import init_tracing  # noqa: E402
from result import Result  # noqa: E402

DEFAULT_GOAL = "What is 2 + 2? Reply with one short sentence ending in FINAL: <answer>."


def main(argv: list[str]) -> int:
    goal = " ".join(argv).strip() or DEFAULT_GOAL

    if init_tracing():
        print("[otel] tracing on — spans below, result at the end.")
    else:
        print(
            "[otel] opentelemetry-sdk not installed — spans are no-ops. "
            "`uv add opentelemetry-sdk` to see the real trace tree."
        )

    start = time.perf_counter()
    result: Result = run_agent(goal)
    elapsed_ms = (time.perf_counter() - start) * 1000.0

    print("\n--- result ---")
    print(json.dumps(result.model_dump(exclude_none=True), indent=2))
    print(f"elapsed: {elapsed_ms:.1f} ms")

    return 0 if result.ok else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except SystemExit:
        raise
    except Exception as exc:  # pragma: no cover - last-resort guard, as in index.ts
        print(f"Unexpected error: {exc}", file=sys.stderr)
        raise SystemExit(99) from exc
