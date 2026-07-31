"""The fs-MCP round trip: a real server subprocess, spoken to over real stdio.

Hermetic by construction. The workspace is pytest's `tmp_path`, the child is
launched on `sys.executable`, and the client's `initialize()` handshake *is* the
readiness signal — no sleeps, no ports, nothing to poll. Leaving the
`connect_fs_client` block terminates the child on the success and the failure
path alike.

`test_sandbox.py` proves the rule in-process; this file proves the same rule
survives the protocol boundary, and that a refusal arrives as `isError` text
rather than as bytes.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path
from typing import TextIO

import pytest
from fs_client import FsToolError, connect_fs_client
from mcp.types import Tool


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    root = tmp_path / "workspace"
    (root / "sub").mkdir(parents=True)
    (root / "notes.md").write_text("buy milk\n", encoding="utf-8")
    (tmp_path / "escape.txt").write_text("secret\n", encoding="utf-8")
    (root / "innocent.txt").symlink_to(tmp_path / "escape.txt")
    return root


@pytest.fixture
def server_stderr(tmp_path: Path) -> Iterator[TextIO]:
    """A real file for the child's stderr, so the suite stays quiet."""
    with (tmp_path / "fs-server-stderr.log").open("w+", encoding="utf-8") as handle:
        yield handle


def test_read_and_list_round_trip_through_the_server(
    workspace: Path, server_stderr: TextIO
) -> None:
    async def scenario() -> tuple[str, str]:
        async with connect_fs_client(workspace, errlog=server_stderr) as files:
            return await files.read_text_file("notes.md"), await files.list_directory(".")

    content, listing = asyncio.run(scenario())

    assert content == "buy milk\n"
    assert "[FILE] notes.md" in listing
    assert "[DIR] sub" in listing


def test_the_server_advertises_exactly_its_two_read_only_tools(
    workspace: Path, server_stderr: TextIO
) -> None:
    async def scenario() -> list[Tool]:
        async with connect_fs_client(workspace, errlog=server_stderr) as files:
            return (await files.session.list_tools()).tools

    tools = {tool.name: tool for tool in asyncio.run(scenario())}

    assert sorted(tools) == ["list_directory", "read_text_file"]
    assert "allowed directory" in (tools["read_text_file"].description or "")

    # The signature is the contract: annotations became the published schema.
    schema = tools["read_text_file"].inputSchema
    assert schema["properties"]["path"] == {"type": "string", "minLength": 1, "title": "Path"}
    assert schema["required"] == ["path"]
    # `path` is defaulted on list_directory, so it is not required there.
    assert "required" not in tools["list_directory"].inputSchema

    # structured_output=False keeps the TypeScript original's bare-content shape.
    assert tools["read_text_file"].outputSchema is None


def test_a_schema_violation_comes_back_in_band(workspace: Path, server_stderr: TextIO) -> None:
    async def scenario() -> str:
        async with connect_fs_client(workspace, errlog=server_stderr) as files:
            result = await files.session.call_tool("read_text_file", {"path": ""})
            return f"{result.isError}: {result.content[0].text}"  # type: ignore[union-attr]

    outcome = asyncio.run(scenario())

    assert outcome.startswith("True: ")
    assert "validation error" in outcome.lower()


@pytest.mark.parametrize(
    "path",
    ["../escape.txt", "/etc/passwd", "innocent.txt"],
)
def test_escapes_are_refused_over_the_wire_and_never_return_bytes(
    workspace: Path, server_stderr: TextIO, path: str
) -> None:
    async def scenario() -> str:
        async with connect_fs_client(workspace, errlog=server_stderr) as files:
            try:
                return await files.read_text_file(path)
            except FsToolError as error:
                return f"REFUSED: {error}"

    outcome = asyncio.run(scenario())

    assert outcome.startswith("REFUSED:")
    assert "Access denied" in outcome
    assert "secret" not in outcome  # the file's contents never crossed the wire


def test_reading_a_directory_is_refused(workspace: Path, server_stderr: TextIO) -> None:
    async def scenario() -> str:
        async with connect_fs_client(workspace, errlog=server_stderr) as files:
            with pytest.raises(FsToolError, match="Not a readable file"):
                await files.read_text_file("sub")
            return "raised"

    assert asyncio.run(scenario()) == "raised"


def test_each_connection_is_bound_to_its_own_workspace(
    workspace: Path, tmp_path: Path, server_stderr: TextIO
) -> None:
    """Two servers, two roots, no crosstalk — and the first one really did
    shut down, or the second `asyncio.run` would never have been reached."""
    other = tmp_path / "other"
    other.mkdir()
    (other / "notes.md").write_text("different world\n", encoding="utf-8")

    async def read_from(root: Path) -> str:
        async with connect_fs_client(root, errlog=server_stderr) as files:
            return await files.read_text_file("notes.md")

    assert asyncio.run(read_from(workspace)) == "buy milk\n"
    assert asyncio.run(read_from(other)) == "different world\n"
