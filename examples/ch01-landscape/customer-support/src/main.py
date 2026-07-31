"""ch01 customer-support entry point - the supervisor pattern as a CLI.

The TypeScript original serves this topology from a Next.js app: a CopilotKit
chat widget streams AG-UI events out of `POST /api/chat`, and a manager approves
refunds from a second page. None of that is ported (see the README) - here one
message goes in as argv or on stdin, and the transcript comes out on stdout.

Run offline (the default - no keys, no network):
    uv run python examples/ch01-landscape/customer-support/src/main.py

Other messages and customers:
    ... /src/main.py "my laptop screen is cracked"
    ... /src/main.py --client-id CLT-002 "I want a refund for my last order"
    echo "what does my warranty cover?" | ... /src/main.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from llm import SupportLlm, make_llm, model_name
from orders import ORDERS, Order
from routing import Domain
from supervisor import Supervisor
from workers import BillingWorker, TechnicalWorker, TriageWorker, Worker

DEFAULT_CLIENT_ID = "CLT-001"
DEFAULT_MESSAGE = "I want a refund for my last order"


def build_workers(llm: SupportLlm, orders: dict[int, Order] = ORDERS) -> dict[Domain, Worker]:
    """The dispatch table: every domain the supervisor can route to."""
    workers: tuple[Worker, ...] = (
        BillingWorker(llm, orders),
        TechnicalWorker(llm, orders),
        TriageWorker(llm),
    )
    return {worker.domain: worker for worker in workers}


def _load_env() -> None:
    """Mirrors the TypeScript `.env.local` loading: read this example's own .env
    if one exists. Absent file or absent package -> silent no-op."""
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - python-dotenv is a root dependency
        return
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def _read_stdin() -> str:
    """A piped message, if there is one; never blocks an interactive terminal."""
    if sys.stdin is None or sys.stdin.isatty():
        return ""
    return sys.stdin.read().strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Customer support supervisor (CLI).")
    parser.add_argument("message", nargs="*", help="the customer message (or pipe it on stdin)")
    parser.add_argument(
        "--client-id",
        default=DEFAULT_CLIENT_ID,
        help=f"the customer's client id (default: {DEFAULT_CLIENT_ID})",
    )
    args = parser.parse_args(argv)

    # .env first, then the seam - it reads its key on construction.
    _load_env()
    llm = make_llm()
    message = " ".join(args.message).strip() or _read_stdin() or DEFAULT_MESSAGE

    mode = f"live -> openrouter ({model_name()})" if llm.live else "offline (keyword router)"
    print(f"mode: {mode}\n")

    supervisor = Supervisor(build_workers(llm), llm)
    for line in supervisor.handle(args.client_id, message).lines():
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
