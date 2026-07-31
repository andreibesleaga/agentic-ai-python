"""The telemetry record and its (mock) backend - the pure core of this example.

Everything an MCP `tools/call` eventually resolves to lives here: the shape of
the data (:class:`TelemetryFacts`) and the lookup that produces it
(:func:`fetch_customer_from_database`). In production that lookup would be a SQL
query or an internal HTTP call; here it returns a fixed record, because the
thing under test is the *protocol*, not the database.

Field names are camelCase on purpose. They are the wire contract published to
every MCP host and shared, byte for byte, with the TypeScript original's
`TelemetryFacts` - so the same JSON payload comes off both servers.

The TypeScript original's one non-deterministic value was
`new Date().toISOString()`. Here the timestamp is *passed in*, and the only code
that reads a clock is :func:`resolve_now` - which honours `TELEMETRY_FAKE_NOW`
so tests can pin the whole payload.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime

from pydantic import BaseModel

# The mock backend's fixed answers, carried over from the TypeScript original.
PLAN = "Enterprise"
ACTIVE_SEATS = 142
BILLING_MRR = 9_800
BILLING_CURRENCY = "USD"

FAKE_NOW_ENV_VAR = "TELEMETRY_FAKE_NOW"


class Billing(BaseModel):
    mrr: int
    currency: str


class TelemetryFacts(BaseModel):
    """camelCase, not snake_case: these are wire field names (see module docstring)."""

    customerId: str
    plan: str
    activeSeats: int
    lastSeenAt: str
    billing: Billing | None = None


def resolve_now() -> str:
    """Read the clock - the one impure line in this module, kept at the edge.

    `TELEMETRY_FAKE_NOW` pins the value so every test assertion over the JSON
    payload is exact; unset, it behaves like the TypeScript
    `new Date().toISOString()`.
    """
    fake = os.environ.get(FAKE_NOW_ENV_VAR)
    if fake:
        return fake
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def fetch_customer_from_database(
    customer_id: str,
    include_billing: bool,
    now: str,
) -> TelemetryFacts:
    """Mock backend; replace with a real SQL / API call in production.

    `billing` stays `None` - and is dropped from the JSON dump entirely - unless
    the caller asked for it, exactly as the TypeScript spread did.
    """
    return TelemetryFacts(
        customerId=customer_id,
        plan=PLAN,
        activeSeats=ACTIVE_SEATS,
        lastSeenAt=now,
        billing=Billing(mrr=BILLING_MRR, currency=BILLING_CURRENCY) if include_billing else None,
    )
