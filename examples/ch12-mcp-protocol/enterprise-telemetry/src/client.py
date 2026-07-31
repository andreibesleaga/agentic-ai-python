"""Tiny demo MCP client: spawns the server over stdio, lists its tools, calls
one, prints the result - proving the server works end-to-end without needing
Claude Desktop / Cursor / any other host.

The spawn recipe is the reusable part. `sys.executable` (not the string
`"python"`) launches the child on *this* interpreter, so a `uv run` parent and
its server subprocess always share one virtualenv.

The SDK's default child environment is a small allowlist (HOME, PATH, SHELL,
TERM, USER, LOGNAME) that deliberately excludes secrets, so anything this
example needs is forwarded explicitly by :func:`forwarded_env`. Tests pass their
own dict instead, which is what makes the offline test run airtight: if the key
is not in the dict, the child cannot see it, whatever sits in your `.env`.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TextIO

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import get_default_environment, stdio_client
from mcp.types import Implementation, TextContent, Tool

SERVER_SCRIPT = Path(__file__).resolve().parent / "server.py"
DEFAULT_CUSTOMER_ID = "CUST-12345"

# Announced to the server during capability negotiation, like the TypeScript
# `new Client({ name, version })`.
CLIENT_INFO = Implementation(name="telemetry-demo-client", version="0.1.0")

# This example's own variables, passed through to the spawned server.
FORWARDED_ENV_VARS = ("OPENROUTER_API_KEY", "OPENROUTER_MODEL", "TELEMETRY_FAKE_NOW")


def forwarded_env() -> dict[str, str]:
    """The subset of the parent environment the server is allowed to inherit."""
    return {name: os.environ[name] for name in FORWARDED_ENV_VARS if name in os.environ}


def server_parameters(env: dict[str, str] | None = None) -> StdioServerParameters:
    """How to launch the server: this interpreter, running `src/server.py`."""
    return StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_SCRIPT)],
        env=get_default_environment() | (env or {}),
    )


@asynccontextmanager
async def connect(
    params: StdioServerParameters,
    errlog: TextIO = sys.stderr,
) -> AsyncIterator[ClientSession]:
    """Spawn the server, negotiate capabilities, yield a ready session.

    Leaving the block closes the session and terminates the child process - on
    the error path too, which is why both suites can spawn freely.
    """
    async with (
        stdio_client(params, errlog=errlog) as (read_stream, write_stream),
        ClientSession(read_stream, write_stream, client_info=CLIENT_INFO) as session,
    ):
        await session.initialize()
        yield session


def _print_tools(tools: list[Tool]) -> None:
    print("\nDiscovered tools:")
    for tool in tools:
        print(f"  - {tool.name} - {tool.description or '(no description)'}")
        print(f"    inputSchema: {json.dumps(tool.inputSchema)}")


async def run_demo(customer_id: str = DEFAULT_CUSTOMER_ID) -> None:
    async with connect(server_parameters(forwarded_env())) as session:
        listed = await session.list_tools()
        _print_tools(listed.tools)

        print(
            f'\nCalling fetch_customer_telemetry(customerId="{customer_id}", '
            f"includeBilling=true)..."
        )
        result = await session.call_tool(
            "fetch_customer_telemetry",
            {"customerId": customer_id, "includeBilling": True},
        )

        print(f"\nisError: {result.isError is True}")
        for part in result.content:
            if isinstance(part, TextContent):
                print(f"---\n{part.text}")
