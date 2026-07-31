"""The audit stages (port of `lib/agent/nodes.ts`).

Every node has the same contract: read the shared state, do one job, return
**only its delta** - never the whole state, and never the accumulated message
history. The `messages` channel concatenates, so a node that returned
`[*state.messages, msg]` would duplicate the history quadratically. The TS suite
locks that with "returns exactly one delta message" tests; so does this port.

Where the TypeScript imports its services as modules (and the tests mock the
module registry), this port takes them in a :class:`Services` bundle passed to
each node. Same seams, no monkeypatching.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from llm import RiskLlm, make_llm
from services.auditor import Intelligence, gather_intelligence
from services.compliance import run_compliance_check
from state import VendorRiskState, ai

# The first 1-3 digit integer in the model's prose is the score - same regex,
# same clamp, same 50 default as the TypeScript original.
_SCORE_RE = re.compile(r"\b([0-9]{1,3})\b")
DEFAULT_SCORE = 50


@dataclass
class Services:
    """Everything a node reaches outside itself, in one injectable bundle."""

    gather: Callable[[str], Intelligence] = gather_intelligence
    compliance: Callable[[str], list[str]] = run_compliance_check
    llm: RiskLlm = field(default_factory=make_llm)


def research_node(state: VendorRiskState, services: Services) -> dict[str, Any]:
    """Stage 1 - Firecrawl scrapes the vendor's /security page; Tavily searches
    for breaches."""
    data = services.gather(state.vendor_url)
    vendor_name = re.sub(r"^https?://", "", state.vendor_url).rstrip("/")
    return {
        "security_data": data.docs,
        "breach_news": data.news,
        "vendor_name": vendor_name,
        "status": "rag_check",
        "messages": [ai(f"Collected security artifacts for {vendor_name}.")],
    }


def compliance_node(state: VendorRiskState, services: Services) -> dict[str, Any]:
    """Stage 2 - checks the scraped docs against internal security policy."""
    gaps = services.compliance(state.security_data or "")
    return {
        "compliance_gaps": gaps,
        "status": "analyzing",
        "messages": [ai(f"Identified {len(gaps)} policy deviation(s).")],
    }


def analysis_node(state: VendorRiskState, services: Services) -> dict[str, Any]:
    """Stage 3 - the LLM scores the vendor's risk from 0-100."""
    text = services.llm.summarize(state.compliance_gaps, state.breach_news)

    match = _SCORE_RE.search(text)
    score = min(100, max(0, int(match.group(1)))) if match else DEFAULT_SCORE

    return {
        "risk_score": score,
        "status": "complete",
        "messages": [ai(text)],
    }


def approval_gate_node(state: VendorRiskState, services: Services) -> dict[str, Any]:
    """Stage 4 - posts the score and halts. Nothing is written anywhere until a
    human decides; this node is the entire human-in-the-loop mechanism."""
    return {
        "status": "awaiting_approval",
        "messages": [
            ai(
                f"Audit complete. Risk Score: {state.risk_score}/100. "
                "Awaiting CISO approval to finalize report."
            )
        ],
    }


def finalize_node(state: VendorRiskState, services: Services) -> dict[str, Any]:
    return {
        "status": "complete",
        "messages": [ai("CISO approved. Final vendor risk report generated.")],
    }


def reject_node(state: VendorRiskState, services: Services) -> dict[str, Any]:
    return {
        "status": "rejected",
        "messages": [ai("CISO rejected. Vendor flagged for manual security review.")],
    }
