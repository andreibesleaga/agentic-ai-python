"""ch12 enterprise-telemetry entry point - runs the demo client, which spawns
`src/server.py` over stdio, lists its tools and calls one.

    uv run python examples/ch12-mcp-protocol/enterprise-telemetry/src/main.py
    uv run python examples/ch12-mcp-protocol/enterprise-telemetry/src/main.py CUST-99999

With no `OPENROUTER_API_KEY` set the tool's summary comes from a deterministic
template, so this always runs offline and always exits 0. To run just the
server (for a real host such as Claude Desktop) launch `src/server.py` instead.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import client


def load_env() -> None:
    """Mirrors the TypeScript `import 'dotenv/config'`: read this example's own
    .env if one exists. Absent file or absent package -> silent no-op, because
    the offline path needs neither."""
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - python-dotenv is a root dependency
        return
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def main(argv: list[str]) -> int:
    load_env()
    customer_id = argv[1] if len(argv) > 1 else client.DEFAULT_CUSTOMER_ID
    asyncio.run(client.run_demo(customer_id))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
