"""Live smoke test: the same stdio round-trip, but with a real OpenRouter key
forwarded to the server, so the summary text comes from a model.

Excluded by default via the root pytest marker filter (`-m "not live"`). Run it
explicitly:
    OPENROUTER_API_KEY=... uv run pytest -m live \
        examples/ch12-mcp-protocol/enterprise-telemetry/tests/live
"""

from __future__ import annotations

import json
import os

import client
import llm
import pytest
from data import Billing, TelemetryFacts
from mcp.types import TextContent

pytestmark = pytest.mark.live

FIXED_NOW = "2026-01-15T09:30:00Z"
CUSTOMER_ID = "CUST-12345"


@pytest.mark.asyncio
async def test_summary_is_llm_generated_when_a_key_is_forwarded() -> None:
    api_key = os.environ.get("OPENROUTER_API_KEY")
    assert api_key, "OPENROUTER_API_KEY must be set for the live smoke test"

    child_env = {"OPENROUTER_API_KEY": api_key, "TELEMETRY_FAKE_NOW": FIXED_NOW}
    async with client.connect(client.server_parameters(child_env)) as session:
        result = await session.call_tool(
            "fetch_customer_telemetry",
            {"customerId": CUSTOMER_ID, "includeBilling": True},
        )

    assert result.isError is not True
    parts = [part for part in result.content if isinstance(part, TextContent)]
    assert len(parts) >= 2
    assert json.loads(parts[1].text)["customerId"] == CUSTOMER_ID

    fallback = llm.template_summary(
        TelemetryFacts(
            customerId=CUSTOMER_ID,
            plan="Enterprise",
            activeSeats=142,
            lastSeenAt=FIXED_NOW,
            billing=Billing(mrr=9800, currency="USD"),
        )
    )
    assert parts[0].text
    assert parts[0].text != fallback  # the live LLM path really executed
