"""MCP stdio client for this example's own filesystem server (ch13).

Spawns `fs_mcp.py` with the current interpreter, bound to one workspace root,
and speaks MCP to it over the child's stdin/stdout. Port of `src/fs-mcp.ts` —
which spawned the npm reference server; here the server is ours, so the
sandbox rule the book is teaching lives in this repo and is unit-tested.

The orchestrator depends on :class:`FileReader`, not on this class: three
methods of the MCP SDK stay behind this seam and the tests inject a plain
in-memory stand-in.
"""

from __future__ import annotations

import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Protocol, TextIO

from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import get_default_environment, stdio_client

SERVER_SCRIPT = Path(__file__).resolve().parent / "fs_mcp.py"

CLIENT_INFO = types.Implementation(name="ch13-personal-agent", version="0.1.0")


class FsToolError(Exception):
    """The server refused the call — most often the sandbox rejecting a path."""


class FileReader(Protocol):
    """The single capability the orchestrator needs from the filesystem."""

    async def read_text_file(self, path: str) -> str: ...


def extract_text(result: types.CallToolResult) -> str:
    """Flatten a tool result to text, turning `isError` into an exception."""
    text = "\n".join(block.text for block in result.content if isinstance(block, types.TextContent))
    if result.isError:
        raise FsToolError(text or "MCP filesystem error")
    return text


class FsClient:
    """The two read-only filesystem tools, as ordinary coroutine methods."""

    def __init__(self, session: ClientSession) -> None:
        #: The live MCP session — public so a caller can list tools or inspect
        #: negotiated capabilities without another connection.
        self.session = session

    async def read_text_file(self, path: str) -> str:
        return extract_text(await self.session.call_tool("read_text_file", {"path": path}))

    async def list_directory(self, path: str = ".") -> str:
        return extract_text(await self.session.call_tool("list_directory", {"path": path}))


@asynccontextmanager
async def connect_fs_client(
    workspace: Path,
    errlog: TextIO = sys.stderr,
) -> AsyncIterator[FsClient]:
    """Spawn the sandboxed server for `workspace` and yield a connected client.

    `sys.executable` (not the string `"python"`) launches the child on *this*
    interpreter, so a `uv run` parent and its server subprocess always share one
    virtualenv — the same spawn recipe as the ch12 MCP example.

    The child's environment is the SDK's small allowlist (HOME, PATH, SHELL,
    TERM, USER, LOGNAME) and nothing else, spelled out here rather than left
    implicit: a filesystem server has no business seeing your API keys. The
    one thing it does need — its sandbox root — arrives as a positional
    argument, so there is no ambient configuration to get wrong.

    Leaving the context closes the session and terminates the child process, on
    the error path too, which is why the caller never gets a bare `close()` to
    forget.
    """
    parameters = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_SCRIPT), str(workspace.resolve())],
        env=get_default_environment(),
    )
    async with (
        stdio_client(parameters, errlog=errlog) as (read_stream, write_stream),
        ClientSession(read_stream, write_stream, client_info=CLIENT_INFO) as session,
    ):
        # The `initialize()` handshake IS the readiness signal - no sleeps, no
        # ports, no polling.
        await session.initialize()
        yield FsClient(session)
