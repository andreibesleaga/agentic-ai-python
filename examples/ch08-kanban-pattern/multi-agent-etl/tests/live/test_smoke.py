"""Live smoke test: the same four-agent board, against real OpenAI models.

Excluded by default via the root pytest marker filter (`-m "not live"`). Run
explicitly with a real key:
    OPENAI_API_KEY=sk-... uv run pytest -m live \
        examples/ch08-kanban-pattern/multi-agent-etl/tests/live

Note what is NOT asserted here: the *content* of the payload. A real model may
phrase the summary or name the JSON keys differently from the offline fake, so
the live test checks the board mechanics - the run reaches the HITL gate, the
gate blocks, approval resumes it, and a non-empty payload comes out.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from kanban import TaskStatus, WorkflowStatus
from llm import DEFAULT_EXTRACTION_MODEL, DEFAULT_REASONING_MODEL, FixtureLlm, make_llm
from pipeline import attach_auto_approval, build_team

pytestmark = pytest.mark.live

SAMPLES = Path(__file__).resolve().parent.parent.parent / "samples"


def test_pipeline_runs_live_end_to_end() -> None:
    llm = make_llm(FixtureLlm(), os.environ.get("OPENAI_API_KEY"))
    assert llm.live, "OPENAI_API_KEY must be set for the live smoke test"

    seen: list[WorkflowStatus] = []
    team = build_team(
        llm=llm,
        samples_dir=SAMPLES,
        extraction_model=DEFAULT_EXTRACTION_MODEL,
        reasoning_model=DEFAULT_REASONING_MODEL,
    )
    team.on_workflow_status_change(seen.append)
    attach_auto_approval(team, lambda _line: None)

    result = team.start()

    assert WorkflowStatus.BLOCKED in seen  # the HITL gate really fired
    assert result.status is WorkflowStatus.FINISHED
    assert result.result.strip()  # shape-only: a non-empty payload
    assert [task.status for task in team.tasks] == [TaskStatus.DONE] * 4
