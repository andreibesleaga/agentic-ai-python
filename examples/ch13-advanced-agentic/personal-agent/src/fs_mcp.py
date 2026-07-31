"""The agent's own filesystem MCP server — and the sandbox that makes it safe.

This is the §13.10 security boundary, and the reason this example ships its own
server instead of depending on a published one: a reader can see, in one
screen, exactly what "the agent may only read inside this directory" means.

The rule, enforced in :func:`resolve_in_sandbox` before any file is touched:

1. A relative path is anchored to the workspace root, so `notes.md` means
   `<workspace>/notes.md` and not "whatever the server's CWD happens to be".
2. An absolute path is left alone — it is *not* rewritten into the sandbox,
   it is checked and rejected.
3. The candidate is fully resolved, which collapses `..` segments **and**
   follows symlinks, and the result must still sit under the resolved root.
   A symlink inside the workspace that points at `/etc` therefore fails.

The server is a normal stdio MCP server: `fs_client.py` spawns it with
`sys.executable`, and it exposes two read-only tools. It is intentionally
read-only — the agent can look, never write.

Run it directly (rarely useful, but it is a real server):

    uv run python examples/ch13-advanced-agentic/personal-agent/src/fs_mcp.py ./agent-home
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field

SERVER_NAME = "ch13-fs"
INSTRUCTIONS = "Read-only access to one directory. Paths outside it are refused."

#: The tool's Python signature is the contract: FastMCP turns these annotations
#: into the JSON Schema it publishes, and validates every call against it before
#: the handler runs. A path is a non-empty string — that much never reaches us.
PathArgument = Annotated[str, Field(min_length=1)]


class SandboxError(Exception):
    """A path escaped the workspace root. The read never happens."""


def resolve_in_sandbox(root: Path, path: str) -> Path:
    """Resolve `path` against `root` and prove the result is inside it.

    Raises :class:`SandboxError` for traversal (`../secrets`), for absolute
    paths outside the root (`/etc/passwd`), and for symlinks that point out.
    """
    resolved_root = root.resolve()
    candidate = Path(path)
    target = candidate if candidate.is_absolute() else resolved_root / candidate
    resolved = target.resolve()
    if not resolved.is_relative_to(resolved_root):
        raise SandboxError(f"Access denied: path outside allowed directory: {path}")
    return resolved


def _entry_label(entry: Path) -> str:
    return f"[DIR] {entry.name}" if entry.is_dir() else f"[FILE] {entry.name}"


def build_server(root: Path) -> FastMCP:
    """A FastMCP server whose every tool is confined to `root`.

    The two tools mirror the ones the TypeScript original called on the npm
    reference server, so the orchestrator's tool names are unchanged. Any
    exception raised inside a tool — a sandbox refusal, a missing file — comes
    back to the client as a tool result with `isError: true`, so the model sees
    the refusal text and can apologise, never the bytes and never a crash.

    `structured_output=False` keeps the response shape identical to the
    TypeScript original's: bare text content parts, no `outputSchema`.
    """
    # WARNING keeps per-request chatter off the child's stderr; the client
    # forwards that stream straight to ours.
    server = FastMCP(SERVER_NAME, instructions=INSTRUCTIONS, log_level="WARNING")

    @server.tool(structured_output=False)
    def read_text_file(path: PathArgument) -> str:
        """Read a UTF-8 text file inside the agent's allowed directory."""
        target = resolve_in_sandbox(root, path)
        if not target.is_file():
            raise FileNotFoundError(f"Not a readable file: {path}")
        return target.read_text(encoding="utf-8")

    @server.tool(structured_output=False)
    def list_directory(path: PathArgument = ".") -> str:
        """List the entries of a directory inside the agent's allowed directory."""
        target = resolve_in_sandbox(root, path)
        if not target.is_dir():
            raise NotADirectoryError(f"Not a directory: {path}")
        return "\n".join(_entry_label(entry) for entry in sorted(target.iterdir()))

    return server


def main(argv: list[str]) -> int:
    """The workspace root arrives as argv, exactly as the npm reference server
    took it in the TypeScript original — one positional argument, no ambient
    configuration to get wrong."""
    if len(argv) < 2:
        print("usage: python fs_mcp.py <workspace-root>", file=sys.stderr)
        return 2
    root = Path(argv[1])
    # Log before run(): mcp.run() blocks and offers no post-connect hook.
    print(f"MCP filesystem server listening on stdio, sandboxed to {root}", file=sys.stderr)
    build_server(root).run(transport="stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
