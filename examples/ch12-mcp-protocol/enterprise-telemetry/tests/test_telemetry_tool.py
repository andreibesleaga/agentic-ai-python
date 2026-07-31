"""In-process tests of the tool's own logic - no subprocess, no protocol.

These pin the parts the stdio round-trip cannot inspect cheaply: the clock seam,
the record the mock backend builds, the deterministic summary template, and the
handler's in-band error branch (reached by injecting a summariser that raises).
"""

from __future__ import annotations

import json

import data
import llm
import pytest
import server
from mcp.types import CallToolResult, TextContent

FIXED_NOW = "2026-01-15T09:30:00Z"
CUSTOMER_ID = "CUST-12345"


def test_fetch_customer_from_database_returns_the_fixed_record() -> None:
    facts = data.fetch_customer_from_database(CUSTOMER_ID, True, FIXED_NOW)
    assert facts.customerId == CUSTOMER_ID
    assert facts.plan == "Enterprise"
    assert facts.activeSeats == 142
    assert facts.lastSeenAt == FIXED_NOW
    assert facts.billing is not None
    assert facts.billing.mrr == 9800
    assert facts.billing.currency == "USD"


def test_billing_is_omitted_from_the_payload_when_not_requested() -> None:
    facts = data.fetch_customer_from_database(CUSTOMER_ID, False, FIXED_NOW)
    assert facts.billing is None
    assert "billing" not in json.loads(facts.model_dump_json(exclude_none=True))


def test_resolve_now_uses_the_fake_clock_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(data.FAKE_NOW_ENV_VAR, FIXED_NOW)
    assert data.resolve_now() == FIXED_NOW


def test_resolve_now_falls_back_to_a_utc_timestamp(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(data.FAKE_NOW_ENV_VAR, raising=False)
    now = data.resolve_now()
    assert now.endswith("Z")
    assert now.startswith("20")


def test_template_summary_is_deterministic() -> None:
    facts = data.fetch_customer_from_database(CUSTOMER_ID, True, FIXED_NOW)
    expected = "Customer CUST-12345 is on the Enterprise plan with 142 active seats."
    assert llm.template_summary(facts) == expected
    assert llm.template_summary(facts) == expected


@pytest.mark.asyncio
async def test_summarize_telemetry_falls_back_without_a_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    facts = data.fetch_customer_from_database(CUSTOMER_ID, False, FIXED_NOW)
    assert await llm.summarize_telemetry(facts) == llm.template_summary(facts)


@pytest.mark.asyncio
async def test_build_telemetry_result_returns_two_text_parts() -> None:
    result = await server.build_telemetry_result(
        CUSTOMER_ID, True, FIXED_NOW, summarize=_fixed_summary
    )
    assert isinstance(result, list)
    assert len(result) == 2
    assert all(isinstance(part, TextContent) for part in result)

    assert result[0].text == "a summary"
    payload = json.loads(result[1].text)
    assert payload["customerId"] == CUSTOMER_ID
    assert payload["lastSeenAt"] == FIXED_NOW
    assert payload["billing"] == {"mrr": 9800, "currency": "USD"}


@pytest.mark.asyncio
async def test_build_telemetry_result_reports_failures_in_band() -> None:
    result = await server.build_telemetry_result(
        CUSTOMER_ID, True, FIXED_NOW, summarize=_raising_summary
    )
    assert isinstance(result, CallToolResult)
    assert result.isError is True
    assert result.content[0].text == "Error: telemetry backend unavailable"


async def _fixed_summary(facts: data.TelemetryFacts) -> str:
    return "a summary"


async def _raising_summary(facts: data.TelemetryFacts) -> str:
    raise RuntimeError("telemetry backend unavailable")
