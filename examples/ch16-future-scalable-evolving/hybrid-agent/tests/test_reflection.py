"""Port of the TypeScript `tests/reflection.test.ts`, case for case.

The timestamp is injected rather than read from the wall clock, so the
assertions are exact instead of approximate.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from reflection import write_reflection

FIXED_NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


def test_appends_a_single_valid_jsonl_line(tmp_path: Path) -> None:
    path = tmp_path / "reflections.jsonl"

    write_reflection(
        str(path),
        goal="test",
        reason="iteration-cap",
        iterations=5,
        trace=[{"rejected": "schema"}],
        now=FIXED_NOW,
    )

    lines = path.read_text(encoding="utf-8").strip().split("\n")
    assert len(lines) == 1

    record = json.loads(lines[0])
    assert record["goal"] == "test"
    assert record["reason"] == "iteration-cap"
    assert record["iterations"] == 5
    assert record["trace"] == [{"rejected": "schema"}]
    # `at` is an ISO-8601 string that round-trips.
    assert isinstance(record["at"], str)
    assert datetime.fromisoformat(record["at"]).isoformat() == record["at"]
    assert record["at"] == FIXED_NOW.isoformat()


def test_appends_on_repeat_call(tmp_path: Path) -> None:
    """The Experience Buffer is append-only."""
    path = tmp_path / "reflections.jsonl"

    write_reflection(str(path), goal="a", reason="iteration-cap", iterations=1, trace=[])
    write_reflection(str(path), goal="b", reason="budget-exhausted", iterations=2, trace=[])

    lines = path.read_text(encoding="utf-8").strip().split("\n")
    assert len(lines) == 2
    assert json.loads(lines[0])["goal"] == "a"
    assert json.loads(lines[1])["goal"] == "b"
