"""Live tier: a real OpenRouter planner + a real MCP server + `LocalSandbox`.

Excluded by default via the root pytest marker filter (`-m "not live"`). Run
explicitly with a real key:

    OPENROUTER_API_KEY=... uv run pytest -m live \
        examples/ch16-future-scalable-evolving/hybrid-agent/tests/live

The Kubernetes tier of the TypeScript original (a real `kind` cluster, real
Docker images, real `kubectl exec`) has no counterpart here — see the README.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from config import DEMO_CUSTOMER_ID, Config
from llm import make_llm
from mcp_client import HttpMcpClient
from orchestrator import HybridContext, run_hybrid_agent
from sandbox import LocalSandbox

pytestmark = pytest.mark.live

SERVER_SCRIPT = Path(__file__).resolve().parent.parent.parent / "src" / "mcp_server.py"

POLL_ATTEMPTS = 200
POLL_INTERVAL_SECONDS = 0.05

GOAL = (
    f"Call query_orders with customerId {DEMO_CUSTOMER_ID} and limit 3, "
    "then run the shell command `echo done`."
)


@pytest.fixture
def endpoint(tmp_path: Path) -> Iterator[str]:
    """A real MCP server on an ephemeral port, torn down on pass and on fail."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = int(probe.getsockname()[1])

    process = subprocess.Popen(
        [sys.executable, str(SERVER_SCRIPT)],
        env={
            **os.environ,
            "MCP_HOST": "127.0.0.1",
            "MCP_PORT": str(port),
            "MCP_DB_DIR": str(tmp_path),
        },
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(POLL_ATTEMPTS):
            try:
                with socket.create_connection(("127.0.0.1", port), 0.25):
                    break
            except OSError:
                time.sleep(POLL_INTERVAL_SECONDS)
        else:
            raise RuntimeError(f"MCP server never started listening on port {port}")
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        process.terminate()
        process.wait(timeout=10)


def test_a_real_plan_reaches_both_the_mcp_server_and_the_sandbox(
    endpoint: str, tmp_path: Path
) -> None:
    config = Config.from_env()
    llm = make_llm(config.api_key, config.model)
    assert llm.live, "OPENROUTER_API_KEY must be set for live tests"

    sandbox = LocalSandbox()
    try:
        result = run_hybrid_agent(
            GOAL,
            HybridContext(
                llm=llm,
                sandbox=sandbox,
                mcp=HttpMcpClient(endpoint),
                budget_tokens=config.token_budget,
                max_iter=config.max_iter,
                reflections_path=str(tmp_path / "reflections.jsonl"),
            ),
        )
    finally:
        sandbox.close()

    assert result.ok is True
    assert result.total_tokens > 0  # a real call really happened
    assert len(result.trace) > 0
