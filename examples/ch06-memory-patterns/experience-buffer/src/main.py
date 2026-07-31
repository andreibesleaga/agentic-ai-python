"""CLI demo: add 10 experiences with mixed priorities, then sample to show that
high-priority entries surface much more often than uniform random.

Run:
    uv run python examples/ch06-memory-patterns/experience-buffer/src/main.py

No API key, no network, no dependencies beyond the repo root's pydantic. The
sampling RNG is seeded and the timestamps are a fixed base, so the demo prints
the same numbers on every run (the TypeScript original uses `Math.random()` and
`Date.now()` directly and therefore drifts run to run).
"""

from __future__ import annotations

import random
import tempfile
import uuid
from pathlib import Path

from buffer import ExperienceBuffer

SEED = 6_007
# A fixed epoch-milliseconds base instead of `Date.now()`: nothing in this demo
# depends on the real clock, so nothing here needs to read it.
BASE_TS = 1_700_000_000_000
TRIALS = 1000


def main() -> int:
    rng = random.Random(SEED)
    directory = Path(tempfile.mkdtemp(prefix="ch06-buffer-"))
    path = directory / "buffer.json"
    buffer = ExperienceBuffer(10, path, rng=rng)

    print(f"\nExperience Buffer demo - capacity 10, persisting to {path}\n")

    for i in range(10):
        success = i % 3 == 0
        buffer.add(
            {
                "id": str(uuid.uuid4()),
                "state": {"step": i},
                "action": "approve" if success else "retry",
                "reward": 1.0 if success else -1.0,
                "outcome": "success" if success else "failure",
                "reflection": None if success else f"step {i}: rejected, retry next time",
                # Failures get the higher replay priority - that is the whole point.
                "priority": 0.2 if success else 1.0,
                "ts": BASE_TS + i,
            }
        )

    print(f"Stored {buffer.size()} experiences.\n")

    counts: dict[str, int] = {}
    for _ in range(TRIALS):
        for e in buffer.sample(3):
            counts[e.id] = counts.get(e.id, 0) + 1

    print(f"Sampling 3 records x {TRIALS} trials. Selection counts (top 5 by frequency):")
    by_id = {e.id: e for e in buffer.list()}
    rows = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
    for exp_id, n in rows[:5]:
        exp = by_id[exp_id]
        reflection = exp.reflection or "-"
        print(f"  {exp.outcome:<8} priority={exp.priority:.2f}  selected={n}x ({reflection})")

    ratio = 1.0 / 0.2
    print(
        f"\nObservation: failures (priority 1.0) are replayed ~{ratio:.0f}x more often "
        "than successes (priority 0.2)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
