"""MCP server for Ch12 §12.9 - exposes a single tool, `fetch_customer_telemetry`.

Teaching point: **the tool's Python signature is the contract.** FastMCP reads
the annotations, builds a pydantic model from them, and publishes the derived
JSON Schema in `tools/list`; the SDK then validates every incoming `tools/call`
against that same schema before this handler ever runs. That is the Python
counterpart of the manuscript's ZodRawShape (§12.9.4) - one declaration, used
for validation *and* for the schema the host shows the LLM.

Two rules the transport imposes, both visible below:

  1. diagnostics go to **stderr** - stdout is reserved for JSON-RPC frames;
  2. failures come back **in-band** as `isError: true`, never as a raised
     exception, so the model can read the error and self-correct.

Run it directly (a host normally does this for you):
    uv run python examples/ch12-mcp-protocol/enterprise-telemetry/src/server.py
"""

from __future__ import annotations

import sys
from collections.abc import Awaitable, Callable
from typing import Annotated

import data
import llm
from data import TelemetryFacts
from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult, TextContent
from pydantic import Field

SERVER_NAME = "enterprise-telemetry-server"
INSTRUCTIONS = "Always validate the customerId before invoking downstream tools."
TOOL_NAME = "fetch_customer_telemetry"
TOOL_DESCRIPTION = "Retrieve real-time telemetry and (optionally) billing for a Customer ID."
MIN_CUSTOMER_ID_LENGTH = 5

# The summariser is injected (see `build_telemetry_result`) so the in-band error
# contract is testable in-process, without a subprocess and without monkeypatching.
Summarizer = Callable[[TelemetryFacts], Awaitable[str]]

# 1. The server announces itself; this metadata is part of capability negotiation.
mcp = FastMCP(name=SERVER_NAME, instructions=INSTRUCTIONS)


async def build_telemetry_result(
    customer_id: str,
    include_billing: bool,
    now: str,
    summarize: Summarizer = llm.summarize_telemetry,
) -> list[TextContent] | CallToolResult:
    """The tool's body, with both collaborators - the clock reading and the
    summariser - passed in rather than reached for.

    Returns the two content parts on success. On failure it returns a
    `CallToolResult` carrying `isError: true`: the host sees a well-formed tool
    result whose text the model can act on, not a protocol-level crash.
    """
    try:
        facts = data.fetch_customer_from_database(customer_id, include_billing, now)
        summary = await summarize(facts)
    except Exception as err:
        return CallToolResult(
            isError=True,
            content=[TextContent(type="text", text=f"Error: {err}")],
        )

    # Structured content goes back to the LLM. For very large payloads, swap an
    # inline content part for a resource_link the agent reads on demand.
    return [
        TextContent(type="text", text=summary),
        TextContent(type="text", text=facts.model_dump_json(indent=2, exclude_none=True)),
    ]


# 2. The tool. `structured_output=False` keeps the response shape identical to
#    the TypeScript original: two text parts and no `outputSchema`.
@mcp.tool(name=TOOL_NAME, description=TOOL_DESCRIPTION, structured_output=False)
async def fetch_customer_telemetry(
    # camelCase parameters on purpose: FastMCP passes validated arguments
    # straight through as keyword arguments, so the Python parameter name IS the
    # JSON field name advertised in `inputSchema` - and it has to match the
    # TypeScript server's, or the same host config would not drive both.
    customerId: Annotated[str, Field(min_length=MIN_CUSTOMER_ID_LENGTH)],
    includeBilling: bool = False,
) -> list[TextContent] | CallToolResult:
    # Diagnostic logging goes to stderr (NEVER print() to stdout on stdio).
    print(f"[telemetry] fetch start customerId={customerId}", file=sys.stderr)
    return await build_telemetry_result(customerId, includeBilling, data.resolve_now())


def main() -> None:
    """Stdio transport for local hosts; swap `transport="streamable-http"` for remote."""
    print("MCP telemetry server listening on stdio.", file=sys.stderr)
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
