"""Ch16 §16.7 — CLI entry point.

Reads the environment once, builds the three collaborators, runs the loop and
prints the typed result. Every decision lives in the modules below; this file
only wires them together.

Offline (no `OPENROUTER_API_KEY`) the planner is deterministic, so the run is
reproducible. If the MCP server is not running the tool step comes back as an
`{"error": ...}` entry in the trace and the run still completes — start the
server in another shell to see real rows.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict

from config import DEMO_CUSTOMER_ID, Config
from llm import make_llm
from mcp_client import HttpMcpClient
from orchestrator import HybridContext, run_hybrid_agent
from sandbox import LocalSandbox

DEFAULT_GOAL = (
    f"Use the query_orders MCP tool to list 3 orders for customer {DEMO_CUSTOMER_ID}. "
    "Then return done."
)


def main(argv: list[str]) -> int:
    config = Config.from_env()
    goal = " ".join(argv).strip() or DEFAULT_GOAL

    llm = make_llm(config.api_key, config.model)
    sandbox = LocalSandbox()
    context = HybridContext(
        llm=llm,
        sandbox=sandbox,
        mcp=HttpMcpClient(config.mcp_endpoint),
        budget_tokens=config.token_budget,
        max_iter=config.max_iter,
        reflections_path=config.reflections_path,
    )

    print(f"goal: {goal}")
    print(f"mode: {'live (OpenRouter)' if llm.live else 'offline (deterministic planner)'}")
    print(f"mcp:  {config.mcp_endpoint}")

    try:
        result = run_hybrid_agent(goal, context)
    finally:
        sandbox.close()

    print("\n--- result ---")
    print(json.dumps(asdict(result), indent=2))
    print(f"reflections: {config.reflections_path}")
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
