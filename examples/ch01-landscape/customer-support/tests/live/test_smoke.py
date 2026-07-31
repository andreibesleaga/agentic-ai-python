"""Live smoke tests: real OpenRouter calls through the same supervisor.

Excluded by default via the root pytest marker filter (`-m "not live"`). Run
explicitly with a real key:

    OPENROUTER_API_KEY=... uv run pytest -m live \
        examples/ch01-landscape/customer-support/tests/live -q

The assertions are deliberately shape-only: a real model's prose is not
deterministic, but its *routing* and the transcript's structure are the
contract, and those must hold live exactly as they do offline.
"""

from __future__ import annotations

import os

import pytest
from llm import make_llm
from main import build_workers
from routing import ROUTING_KEYWORDS
from supervisor import Supervisor

pytestmark = pytest.mark.live

needs_key = pytest.mark.skipif(
    not os.environ.get("OPENROUTER_API_KEY"), reason="needs OPENROUTER_API_KEY"
)


@needs_key
def test_the_model_classifies_a_hardware_complaint() -> None:
    llm = make_llm()
    assert llm.live
    decision = Supervisor(build_workers(llm), llm).route("My laptop screen is cracked")

    assert decision.domain in ROUTING_KEYWORDS
    # A model that answers unusably degrades to the keyword table, which would
    # also say "technical" - either way the ticket must reach the specialist.
    assert decision.domain == "technical"


@needs_key
def test_a_live_refund_run_produces_the_same_transcript_shape() -> None:
    llm = make_llm()
    transcript = Supervisor(build_workers(llm), llm).handle(
        "CLT-001", "I want a refund for my last order"
    )

    assert transcript.decision.domain == "billing"
    assert [call.name for call in transcript.reply.tool_calls] == [
        "lookup_orders",
        "check_refund_eligibility",
    ]
    assert transcript.reply.text  # phrased by the model, not empty
    assert transcript.reply.requires_human_approval is True
    assert transcript.lines()[-1] == "[Supervisor] resolution: pending manager approval"
