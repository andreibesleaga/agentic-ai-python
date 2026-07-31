"""Ch16 §16.7.1 acceptance (d) — write a reflection on exhaustion.

When the loop runs out of iterations or tokens it appends one JSON line to the
§6.4 Experience Buffer. JSONL keeps the hook portable: swap the path for an S3
object, a vector DB or stdout without touching the orchestrator.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True)
class Reflection:
    """One append-only Experience Buffer record."""

    at: str  # ISO-8601 timestamp
    goal: str
    reason: str
    iterations: int
    trace: list[Any]


def write_reflection(
    path: str,
    *,
    goal: str,
    reason: str,
    iterations: int,
    trace: list[Any],
    now: datetime | None = None,
) -> Reflection:
    """Append one reflection to ``path`` and return the record written.

    ``now`` is injectable so tests assert on an exact timestamp instead of a
    wall clock; the CLI leaves it unset and gets the current UTC time.
    """
    stamped = now if now is not None else datetime.now(UTC)
    record = Reflection(
        at=stamped.isoformat(),
        goal=goal,
        reason=reason,
        iterations=iterations,
        trace=trace,
    )
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(asdict(record)) + "\n")
    return record
