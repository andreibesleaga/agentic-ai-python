"""
Live smoke test: requires a real OPENROUTER_API_KEY. Excluded from the
default offline run by the root pytest config's `-m "not live"`.
"""

from __future__ import annotations

import asyncio
from trace import system_clock

import pytest
from archetypes.hierarchical import hierarchical_script, run_hierarchical
from llm import make_llm
from metrics import MetricsCollector
from tickets import Ticket

pytestmark = pytest.mark.live


def test_hierarchical_live_over_a_single_ticket() -> None:
    ticket = Ticket(id="T1", text="I forgot my password, can't log in.")
    llm = make_llm(hierarchical_script())
    assert llm.live, "OPENROUTER_API_KEY must be set for the live smoke test"

    metrics = MetricsCollector("hierarchical", system_clock)
    result = asyncio.run(run_hierarchical(llm, [ticket], metrics))

    assert len(result.resolutions) == 1
    resolution = result.resolutions[0]
    assert resolution.ticket_id == "T1"
    assert resolution.draft_reply.strip() != ""
    assert metrics.snapshot().llm_calls > 0
