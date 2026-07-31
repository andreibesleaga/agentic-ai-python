"""Ch16 §16.7.7 — the localized MCP server, SQLite-backed.

One validated tool, `query_orders`, served over **Streamable HTTP** by the
official `mcp` Python SDK. The server is started with
``stateless_http=True``, which is the Python equivalent of the TypeScript
original's "no session id" setup: every request gets a fresh transport, so
independent clients can hit the same URL without session juggling.

Run it with:
    uv run python examples/ch16-future-scalable-evolving/hybrid-agent/src/mcp_server.py

Environment: `MCP_HOST` (default 127.0.0.1), `MCP_PORT` (default 8080),
`MCP_DB_DIR` (default the example's own `data/`).
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID

from mcp.server.fastmcp import FastMCP
from pydantic import Field
from seed import database_path, default_db_dir, open_database, seed_if_empty

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8080

MAX_LIMIT = 50

SELECT_ORDERS = "SELECT id, status, total FROM orders WHERE customer_id = ? ORDER BY id LIMIT ?"


def query_orders_rows(db_path: Path, customer_id: str, limit: int) -> list[dict[str, Any]]:
    """The whole data layer: one parameterised read, one connection per call.

    A connection per call is deliberate — the server runs the tool on a worker
    thread, and SQLite connections are not shareable across threads.
    """
    conn = sqlite3.connect(db_path)
    try:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(SELECT_ORDERS, (customer_id, limit)).fetchall()
    finally:
        conn.close()
    return [dict(row) for row in rows]


def build_server(db_path: Path, host: str, port: int) -> FastMCP:
    """Wire the one tool the chapter needs onto a Streamable-HTTP server."""
    server = FastMCP("edge-data", host=host, port=port, stateless_http=True, log_level="WARNING")

    @server.tool(
        name="query_orders",
        title="Query orders",
        description="Return up to `limit` orders for a customer by UUID.",
        # Unstructured (text) content, matching the TypeScript original's
        # `content: [{ type: "text", text: JSON.stringify({ rows }) }]`.
        structured_output=False,
    )
    def query_orders(
        # camelCase on purpose: FastMCP publishes the Python parameter names as
        # the JSON fields of `inputSchema`, so they have to match the TypeScript
        # server's or the same host config would not drive both.
        customerId: UUID,
        limit: Annotated[int, Field(ge=1, le=MAX_LIMIT)],
    ) -> str:
        """Argument validation happens here, at the protocol boundary: a
        non-UUID customer id or an out-of-range limit never reaches SQLite —
        the SDK answers the caller with an error result instead."""
        return json.dumps({"rows": query_orders_rows(db_path, str(customerId), limit)})

    return server


def main() -> int:
    db_dir = default_db_dir()
    host = os.environ.get("MCP_HOST") or DEFAULT_HOST
    port = int(os.environ.get("MCP_PORT") or DEFAULT_PORT)

    conn = open_database(db_dir)
    try:
        inserted = seed_if_empty(conn)
    finally:
        conn.close()
    if inserted:
        print(f"[mcp] seeded {inserted} orders", file=sys.stderr)

    print(f"[mcp] listening on http://{host}:{port}/mcp", file=sys.stderr)
    build_server(database_path(db_dir), host, port).run(transport="streamable-http")
    return 0


if __name__ == "__main__":
    sys.exit(main())
