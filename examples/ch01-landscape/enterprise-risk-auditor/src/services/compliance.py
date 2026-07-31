"""Compliance RAG stand-in (port of `lib/services/compliance.ts`), unchanged in spirit.

In a full implementation this would embed the vendor's security docs and query a
vector DB of internal policy. For the Chapter 1 example it is deliberate,
readable string matching: the teaching point is *where* the check sits in the
pipeline and what it returns, not how clever the retrieval is. Keeping it
dependency-free also keeps this stage perfectly deterministic - the same docs
always produce the same gap list, in the same order.
"""

from __future__ import annotations

INTERNAL_SECURITY_POLICIES = [
    "Must support MFA (Multi-Factor Authentication)",
    "Must have SOC2 Type II or ISO 27001 certification",
    "Must use AES-256 encryption for data at rest",
    "Must have a public vulnerability disclosure program",
]


def run_compliance_check(vendor_markdown: str) -> list[str]:
    """Returns one gap string per unmet policy. Never raises: unreadable or
    empty docs simply mean every policy is unproven."""
    gaps: list[str] = []
    lowered = vendor_markdown.lower()

    if "mfa" not in lowered and "multi-factor" not in lowered:
        gaps.append("MFA implementation not explicitly mentioned in security docs.")

    # Certification names are matched case-sensitively, exactly as the TS original.
    if "SOC2" not in vendor_markdown and "ISO 27001" not in vendor_markdown:
        gaps.append("Standard security certifications (SOC2/ISO) missing or not found.")

    if "aes-256" not in lowered and "aes 256" not in lowered:
        gaps.append("AES-256 encryption at rest not explicitly documented.")

    if "vulnerability disclosure" not in lowered and "responsible disclosure" not in lowered:
        gaps.append("No public vulnerability disclosure program found in security docs.")

    return gaps
