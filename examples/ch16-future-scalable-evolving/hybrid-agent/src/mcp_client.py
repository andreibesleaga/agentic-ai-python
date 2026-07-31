"""Ch16 §16.7 — minimal MCP client.

The manuscript writes ``ctx.mcp.callTool(tool, args)``. We keep that surface
and back it with the official `mcp` Python SDK over the Streamable-HTTP
transport.

Each call opens a fresh session. That is intentional: the server runs
stateless (no session id), so cross-call client state is neither possible nor
desirable — one handshake per tool call keeps the code simple and the test
surface deterministic.

The SDK is async and the rest of this example is synchronous, so the one
``asyncio.run`` bridge lives here, at the edge, and nothing else in the
example has to be async. A fresh event loop per call matches the fresh
session per call.
"""

from __future__ import annotations

import asyncio
from typing import Any, Protocol

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import Implementation

CLIENT_INFO = Implementation(name="hybrid-agent", version="0.1.0")


def _root_cause(error: BaseException) -> BaseException:
    """Unwrap the ExceptionGroup anyio wraps transport failures in, so the
    trace shows `ConnectError: ...` instead of "1 sub-exception"."""
    while isinstance(error, BaseExceptionGroup) and error.exceptions:
        error = error.exceptions[0]
    return error


class McpClient(Protocol):
    """What the orchestrator needs from an MCP client, and nothing more."""

    def call_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]: ...


class HttpMcpClient:
    """Talks to a Streamable-HTTP MCP server at ``endpoint``."""

    def __init__(self, endpoint: str) -> None:
        self._endpoint = endpoint

    def call_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Call one tool and return the result as plain JSON-able data.

        Transport failures come back as ``{"error": ...}`` rather than an
        exception, so an unreachable server shows up honestly in the trace
        instead of aborting the run. Tool-level failures already arrive this
        way from the protocol: the server answers with ``isError: true``.
        """
        try:
            return asyncio.run(self._call(name, args))
        except Exception as exc:
            cause = _root_cause(exc)
            return {"error": f"{type(cause).__name__}: {cause}"}

    async def _call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        async with (
            streamable_http_client(self._endpoint) as (read_stream, write_stream, _),
            ClientSession(read_stream, write_stream, client_info=CLIENT_INFO) as session,
        ):
            await session.initialize()
            result = await session.call_tool(name, args)
            return result.model_dump(mode="json")
