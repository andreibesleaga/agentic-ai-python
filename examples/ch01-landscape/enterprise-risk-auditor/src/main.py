"""ch01 enterprise-risk-auditor entry point - the whole audit as a CLI.

The TypeScript original mounts this agent behind two Next.js API routes
(`POST /api/agent` starts the audit, `POST /api/approve` resumes it) and drives
them from a React dashboard. The frontend is not ported; the two routes become
two calls in one script, which makes the halting approval gate *more* visible,
not less: the pipeline stops, prints the score, and only then applies the
decision.

Run offline (the default - no keys, no network):
    uv run python examples/ch01-landscape/enterprise-risk-auditor/src/main.py

Other vendors and decisions:
    ... /src/main.py --vendor-url https://northwind-secure.example
    ... /src/main.py --decision reject
    ... /src/main.py --json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

from agent.graph import create_risk_graph
from agent.nodes import Services
from state import VendorRiskState, human

DEFAULT_VENDOR_URL = "https://acme.com"

# Fixed thread id: a CLI run is a single audit, and a constant keeps the output
# reproducible (the TypeScript route mints a UUID per request instead).
THREAD_ID = "cli-audit"


def _load_env() -> None:
    """Mirrors the TypeScript `.env.local` loading: read this example's own .env
    if one exists. Absent file or absent package -> silent no-op."""
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - python-dotenv is a root dependency
        return
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def _print_new_messages(state: VendorRiskState, already_printed: int) -> int:
    for message in state.messages[already_printed:]:
        print(f"  [{message.role}] {message.content}")
    return len(state.messages)


def run(vendor_url: str, approved: bool, services: Services) -> VendorRiskState:
    """Start the audit, halt at the gate, apply the decision, resume. This is
    the two-request TypeScript flow collapsed into one function."""
    graph = create_risk_graph(services, checkpoints={})

    initial = VendorRiskState(
        vendor_url=vendor_url,
        messages=[human(f"Begin vendor risk audit for: {vendor_url}")],
    )

    # --- request 1: run to the approval gate --------------------------------
    halted = graph.invoke(initial, THREAD_ID)
    printed = _print_new_messages(halted, 0)
    print(f"\n  status: {halted.status}  |  risk score: {halted.risk_score}/100")
    print(f"  compliance gaps: {len(halted.compliance_gaps)}")

    # --- the human decision -------------------------------------------------
    print(f"\nCISO decision: {'APPROVE' if approved else 'REJECT'}")
    graph.update_state(THREAD_ID, approved=approved)

    # --- request 2: resume from the checkpoint ------------------------------
    final = graph.invoke(None, THREAD_ID)
    _print_new_messages(final, printed)
    return final


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Enterprise vendor risk auditor (CLI).")
    parser.add_argument(
        "--vendor-url",
        default=DEFAULT_VENDOR_URL,
        help=f"vendor to audit (default: {DEFAULT_VENDOR_URL})",
    )
    parser.add_argument(
        "--decision",
        choices=("approve", "reject"),
        default="approve",
        help="the CISO decision applied at the approval gate (default: approve)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="also print the final state as JSON",
    )
    args = parser.parse_args(argv)

    # .env first, then build the services - each seam reads its key on construction.
    _load_env()
    services = Services()

    live = []
    if services.llm.live:
        live.append("openai")
    if os.environ.get("FIRECRAWL_API_KEY"):
        live.append("firecrawl")
    if os.environ.get("TAVILY_API_KEY"):
        live.append("tavily")

    print(f"Auditing {args.vendor_url}")
    print(f"  mode: {'live -> ' + ', '.join(live) if live else 'offline (fixtures + template)'}\n")

    final = run(args.vendor_url, args.decision == "approve", services)

    print(f"\nFinal status: {final.status}  |  risk score: {final.risk_score}/100")
    if args.json:
        print(json.dumps(asdict(final), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
