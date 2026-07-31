"""Live smoke test: one real Gemini multimodal call through the whole pipeline.

Excluded by default via the root pytest marker filter (`-m "not live"`). Run
explicitly with a real key:
    GOOGLE_API_KEY=... uv run pytest -m live \
        examples/ch01-landscape/eco-pharma-redesigner/tests/live
"""

from __future__ import annotations

from pathlib import Path

import pytest
from llm import make_llm
from pipeline import run_auditor_agent, run_esg_agent, run_vision_agent

pytestmark = pytest.mark.live

IMAGE = Path(__file__).resolve().parents[2] / "fixtures" / "blister_pack.png"


def test_pipeline_runs_live_once() -> None:
    llm = make_llm()
    assert llm.live, "GOOGLE_API_KEY (or GEMINI_API_KEY) must be set for live smoke tests"

    context = run_vision_agent(
        llm,
        IMAGE.read_bytes(),
        "Amoxicillin 500mg. Highly sensitive to moisture. Keep below 25C.",
    )
    proposals = run_esg_agent(llm, context)
    report = run_auditor_agent(llm, context, proposals)

    # Shape-only assertions: a live model's wording is not deterministic.
    assert context.chemical_constraints
    assert proposals.proposed_alternatives
    assert report.approved_redesign.material
    assert report.approved_redesign.justification
