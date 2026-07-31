"""Triage: the supervisor's routing decision, and the offline routing table.

This is the teaching point of the whole example. A supervisor is not a
framework - it is a classifier plus a dispatch table. Here the classifier has
two interchangeable implementations:

  - the model, when a key is set (`TRIAGE_SYSTEM_PROMPT`, one word back);
  - :func:`route_by_keywords`, always, when the model has nothing to say.

The offline router is a **table, not an if/elif ladder**: `ROUTING_KEYWORDS`
maps each domain to the substrings that vote for it, the domain with the most
votes wins, ties break toward the first domain in the table, and a message that
matches nothing goes to the generalist. Adding a domain is a data edit.

`RouteDecision` is the handoff contract: it carries not just *where* the ticket
went but *why* (`summary`) and *who decided* (`source`), which is what makes a
routing bug debuggable from the transcript alone.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Domain = Literal["billing", "technical", "triage"]

# Where an unclassifiable message goes: the generalist, exactly as the
# TypeScript graph's conditional edge defaults to its FAQ worker.
DEFAULT_DOMAIN: Domain = "triage"

# The TypeScript original's triage system prompt, re-pointed at this port's
# three domains (it had four; see the README's simplifications section).
TRIAGE_SYSTEM_PROMPT = """\
You are a customer support triage agent for a consumer electronics company.

Your job is to classify the customer's message into exactly one of these domains:
- "billing" - refund requests, payment issues, order disputes, returns
- "technical" - device issues, broken screens, hardware failures, replacement \
requests, technician visits, on-site repair appointments
- "triage" - warranty status inquiries, coverage questions, general product info

Answer with the domain name and nothing else."""

# Lower-cased substrings. Order matters twice: the first domain wins a tie, and
# the matched keywords are reported in table order.
ROUTING_KEYWORDS: dict[Domain, tuple[str, ...]] = {
    "billing": (
        "refund",
        "payment",
        "invoice",
        "billed",
        "billing",
        "overcharged",
        "order",
        "receipt",
        "dispute",
        "money back",
        "credit card",
    ),
    "technical": (
        "broken",
        "cracked",
        "shattered",
        "screen",
        "battery",
        "overheating",
        "defect",
        "damaged",
        "not working",
        "won't turn on",
        "hardware",
        "replace",
        "repair",
        "technician",
        "appointment",
        "on-site",
        "visit",
        "schedule",
    ),
    "triage": (
        "warranty",
        "coverage",
        "covered",
        "expire",
        "policy",
        "manual",
        "how do i",
        "what is",
        "question",
    ),
}

# The offline confidence rule, spelled out so the number is never mysterious.
BASE_CONFIDENCE = 0.5
PER_KEYWORD_CONFIDENCE = 0.15
MAX_CONFIDENCE = 0.95
NO_MATCH_CONFIDENCE = 0.3


@dataclass(frozen=True)
class RouteDecision:
    """The handoff contract - the TypeScript `TriageResult` plus its provenance."""

    domain: Domain
    confidence: float
    summary: str
    source: Literal["keywords", "llm"]


def route_by_keywords(message: str) -> RouteDecision:
    """Score every domain by how many of its keywords the message contains."""
    text = message.lower()
    matches = {
        domain: [word for word in keywords if word in text]
        for domain, keywords in ROUTING_KEYWORDS.items()
    }
    best = max(matches, key=lambda domain: len(matches[domain]))
    matched = matches[best]

    if not matched:
        return RouteDecision(
            domain=DEFAULT_DOMAIN,
            confidence=NO_MATCH_CONFIDENCE,
            summary="no routing keyword matched",
            source="keywords",
        )

    confidence = min(MAX_CONFIDENCE, BASE_CONFIDENCE + PER_KEYWORD_CONFIDENCE * len(matched))
    return RouteDecision(
        domain=best,
        confidence=round(confidence, 2),
        summary=f"matched {', '.join(matched)}",
        source="keywords",
    )
