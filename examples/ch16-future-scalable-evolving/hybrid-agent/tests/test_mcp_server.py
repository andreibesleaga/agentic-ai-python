"""Port of the TypeScript `tests/mcp-server.test.ts` — real subprocess, real client.

Spawns the MCP server on an **ephemeral port** with its SQLite database in a
`tmp_path` directory (never the repo tree), then drives it through the real
`HttpMcpClient` over Streamable HTTP. Nothing but localhost: no LLM, no key,
no Docker, no Kubernetes.

Two things this file is careful about:

  * readiness is a **TCP poll**, never a sleep-and-hope — and the poll gives up
    early if the child has already died, so a broken server fails fast with its
    exit code instead of timing out;
  * teardown lives in a `finally`, so the subprocess dies whether the
    assertions pass or fail.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from config import DEMO_CUSTOMER_ID
from mcp_client import HttpMcpClient
from seed import ORDER_COUNT, database_path

SERVER_SCRIPT = Path(__file__).resolve().parent.parent / "src" / "mcp_server.py"

POLL_ATTEMPTS = 200
POLL_INTERVAL_SECONDS = 0.05
CONNECT_TIMEOUT_SECONDS = 0.25


def free_port() -> int:
    """Ask the OS for an unused port and hand the number to the server."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def wait_until_listening(port: int, process: subprocess.Popen[bytes]) -> None:
    """Poll the port until the server accepts a connection."""
    for _ in range(POLL_ATTEMPTS):
        if process.poll() is not None:
            raise RuntimeError(f"MCP server exited early with code {process.returncode}")
        try:
            with socket.create_connection(("127.0.0.1", port), CONNECT_TIMEOUT_SECONDS):
                return
        except OSError:
            time.sleep(POLL_INTERVAL_SECONDS)
    raise RuntimeError(f"MCP server never started listening on port {port}")


def terminate(process: subprocess.Popen[bytes]) -> None:
    """Ask the server to stop, then insist."""
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=10)


@pytest.fixture(scope="module")
def db_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("mcp-db")


@pytest.fixture(scope="module")
def endpoint(db_dir: Path) -> Iterator[str]:
    """One server subprocess for the module, on a port nobody else holds."""
    port = free_port()
    process = subprocess.Popen(
        [sys.executable, str(SERVER_SCRIPT)],
        env={
            **os.environ,
            "MCP_HOST": "127.0.0.1",
            "MCP_PORT": str(port),
            "MCP_DB_DIR": str(db_dir),
        },
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_until_listening(port, process)
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        terminate(process)


def test_returns_rows_for_a_known_customer(endpoint: str) -> None:
    result = HttpMcpClient(endpoint).call_tool(
        "query_orders", {"customerId": DEMO_CUSTOMER_ID, "limit": 3}
    )

    assert "error" not in result, result
    assert result["isError"] is False
    assert result["content"][0]["type"] == "text"

    rows = json.loads(result["content"][0]["text"])["rows"]
    assert 0 < len(rows) <= 3
    assert rows[0]["id"].startswith("ord-")
    # The tool projects three columns server-side; the model never sees the rest.
    assert set(rows[0]) == {"id", "status", "total"}


def test_rejects_a_non_uuid_customer_id(endpoint: str) -> None:
    result = HttpMcpClient(endpoint).call_tool(
        "query_orders", {"customerId": "not-a-uuid", "limit": 5}
    )

    # Argument validation failures come back in-band as an error *result*, not
    # as an exception — and the query never reached SQLite.
    assert result["isError"] is True


def test_rejects_a_limit_above_the_cap(endpoint: str) -> None:
    result = HttpMcpClient(endpoint).call_tool(
        "query_orders", {"customerId": DEMO_CUSTOMER_ID, "limit": 500}
    )

    assert result["isError"] is True


def test_an_unknown_customer_returns_an_empty_row_set(endpoint: str) -> None:
    result = HttpMcpClient(endpoint).call_tool(
        "query_orders",
        {"customerId": "ffffffff-ffff-ffff-ffff-ffffffffffff", "limit": 5},
    )

    assert result["isError"] is False
    assert json.loads(result["content"][0]["text"]) == {"rows": []}


def test_the_server_seeded_its_own_database(endpoint: str, db_dir: Path) -> None:
    """The seed ran on startup, into tmp_path — never into the repo tree."""
    assert database_path(db_dir).is_file()

    # 50 orders spread over 3 customers: the demo customer owns every third one.
    result = HttpMcpClient(endpoint).call_tool(
        "query_orders", {"customerId": DEMO_CUSTOMER_ID, "limit": 50}
    )
    rows = json.loads(result["content"][0]["text"])["rows"]
    assert len(rows) == len(range(0, ORDER_COUNT, 3))


def test_an_unreachable_server_becomes_an_error_value() -> None:
    """The client degrades instead of aborting the run — see `mcp_client.py`."""
    result = HttpMcpClient(f"http://127.0.0.1:{free_port()}/mcp").call_tool("query_orders", {})

    assert "error" in result
