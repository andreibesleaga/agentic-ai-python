"""End-to-end test: spawns the MCP server as a real subprocess over stdio and
asserts every §12.9 acceptance criterion (Table 12-4).

Hermetic by construction. The child's environment is the dict below - the SDK's
default allowlist plus `TELEMETRY_FAKE_NOW` - so the server can neither see an
`OPENROUTER_API_KEY` from your `.env` nor read a wall clock, and every assertion
below is exact. No sleeps, no ports: the client's `initialize()` handshake *is*
the readiness signal, and leaving the `connect()` block terminates the child on
the success and the failure path alike.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from contextlib import AbstractAsyncContextManager
from importlib.metadata import version
from pathlib import Path
from typing import TextIO

import client
import llm
import pytest
import server
from data import Billing, TelemetryFacts
from mcp import ClientSession
from mcp.types import ContentBlock, TextContent

FIXED_NOW = "2026-01-15T09:30:00Z"
CUSTOMER_ID = "CUST-12345"
TOO_SHORT_CUSTOMER_ID = "x"

# No OPENROUTER_API_KEY here: the offline path is enforced by the child's
# environment, not by hoping the developer's shell is clean.
OFFLINE_CHILD_ENV = {"TELEMETRY_FAKE_NOW": FIXED_NOW}


@pytest.fixture
def server_stderr(tmp_path: Path) -> Iterator[TextIO]:
    """A real file for the child's stderr, so test (c) can read it back."""
    with (tmp_path / "server-stderr.log").open("w+", encoding="utf-8") as handle:
        yield handle


def connected(errlog: TextIO) -> AbstractAsyncContextManager[ClientSession]:
    """One offline server subprocess, torn down when the `async with` block ends."""
    return client.connect(client.server_parameters(OFFLINE_CHILD_ENV), errlog=errlog)


def text_parts(content: Sequence[ContentBlock]) -> list[TextContent]:
    return [part for part in content if isinstance(part, TextContent)]


@pytest.mark.asyncio
async def test_a_tool_is_registered_with_a_derived_input_schema(server_stderr: TextIO) -> None:
    async with connected(server_stderr) as session:
        tools = (await session.list_tools()).tools

    assert len(tools) == 1
    tool = tools[0]
    assert tool.name == "fetch_customer_telemetry"
    assert tool.description

    schema = tool.inputSchema
    assert schema["type"] == "object"
    assert schema["properties"]["customerId"]["type"] == "string"
    assert schema["properties"]["customerId"]["minLength"] == 5
    assert schema["properties"]["includeBilling"]["type"] == "boolean"
    assert "customerId" in schema["required"]


@pytest.mark.asyncio
async def test_b1_invalid_input_is_returned_as_is_error_never_raised(server_stderr: TextIO) -> None:
    async with connected(server_stderr) as session:
        # customerId "x" violates the schema's minLength: 5.
        result = await session.call_tool(
            "fetch_customer_telemetry",
            {"customerId": TOO_SHORT_CUSTOMER_ID},
        )

    assert result.isError is True
    parts = text_parts(result.content)
    assert len(parts) > 0
    assert len(parts[0].text) > 0


@pytest.mark.asyncio
async def test_b2_happy_path_returns_structured_content(server_stderr: TextIO) -> None:
    async with connected(server_stderr) as session:
        result = await session.call_tool(
            "fetch_customer_telemetry",
            {"customerId": CUSTOMER_ID, "includeBilling": True},
        )

    assert result.isError is not True
    parts = text_parts(result.content)
    assert len(parts) >= 2

    # The second text part is the JSON-serialised payload.
    payload = json.loads(parts[1].text)
    assert payload["customerId"] == CUSTOMER_ID
    assert payload["plan"] == "Enterprise"
    assert payload["activeSeats"] == 142
    assert payload["billing"] == {"mrr": 9800, "currency": "USD"}
    assert payload["lastSeenAt"] == FIXED_NOW  # the fake clock reached the child

    # Offline mode: the first text part is the deterministic template. The live
    # counterpart of this assertion lives in tests/live/test_smoke.py.
    assert parts[0].text == llm.template_summary(
        TelemetryFacts(
            customerId=CUSTOMER_ID,
            plan="Enterprise",
            activeSeats=142,
            lastSeenAt=FIXED_NOW,
            billing=Billing(mrr=9800, currency="USD"),
        )
    )


@pytest.mark.asyncio
async def test_c_stdout_carries_only_json_rpc_diagnostics_go_to_stderr(
    server_stderr: TextIO,
) -> None:
    async with connected(server_stderr) as session:
        await session.call_tool("fetch_customer_telemetry", {"customerId": CUSTOMER_ID})

    # Every stdout byte that reached the client was framed JSON-RPC - a stray
    # print() would have broken the parser before we got here. Pin the other
    # half of the discipline directly: the diagnostics landed on stderr.
    server_stderr.seek(0)
    captured = server_stderr.read()
    assert "MCP telemetry server listening on stdio." in captured
    assert "[telemetry] fetch start" in captured


@pytest.mark.asyncio
async def test_d_official_mcp_sdk_and_negotiated_capabilities(server_stderr: TextIO) -> None:
    # The Python counterpart of the TypeScript suite's "strict tsc + SDK major
    # pin": the official SDK is v1, and the tool capability really was
    # negotiated over the wire rather than assumed.
    assert version("mcp").split(".")[0] == "1"

    async with connected(server_stderr) as session:
        capabilities = session.get_server_capabilities()

    assert capabilities is not None
    assert capabilities.tools is not None
    assert server.mcp.name == "enterprise-telemetry-server"
    assert server.mcp.instructions == server.INSTRUCTIONS
