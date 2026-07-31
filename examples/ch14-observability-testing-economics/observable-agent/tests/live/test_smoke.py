"""LIVE — exercises the real OpenRouter API. Port of `tests/live/live.test.ts`.

Excluded by default via the root pytest config (`addopts = -m "not live"`), so
a stray `OPENROUTER_API_KEY` in the shell can never bill you from a plain
`uv run pytest`. Run it explicitly:

    uv run pytest -m live \\
        examples/ch14-observability-testing-economics/observable-agent/tests/live

Three real calls: plan, (maybe) plan again, verify.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from agent import run_agent  # noqa: E402

pytestmark = pytest.mark.live


@pytest.mark.skipif(
    not os.environ.get("OPENROUTER_API_KEY"),
    reason="OPENROUTER_API_KEY must be set for the live smoke test",
)
def test_run_agent_against_real_openrouter() -> None:
    result = run_agent(
        "Reply with exactly: FINAL: hello. Do not include any other text."
    )

    if not result.ok:
        print(f"live agent did not pass: {result.model_dump(exclude_none=True)}")

    # The §14.9 contract: a typed Result, iterations recorded, tokens recorded,
    # no crash. The verifier may PASS or REJECT depending on what the model
    # said — both are valid outcomes for a live smoke. The only thing we will
    # not tolerate is the loop running away from its own guards:
    # budget-exhausted or wall-clock-exceeded are bugs in the guard logic, not
    # in the model.
    assert result.reason not in ("budget-exhausted", "wall-clock-exceeded")
    assert result.iterations > 0
    assert isinstance(result.total_tokens, int)
