"""Compliance stage - a direct translation of `tests/compliance.test.ts`.

Same six cases, same assertions. `run_compliance_check` is synchronous here
(the TypeScript version is `async` only because its signature promises a future
vector-DB call), so the `resolves.toBeInstanceOf(Array)` case becomes a plain
return-type check.
"""

from __future__ import annotations

from services.compliance import INTERNAL_SECURITY_POLICIES, run_compliance_check


def test_exports_a_non_empty_policies_array() -> None:
    assert len(INTERNAL_SECURITY_POLICIES) > 0


def test_no_gaps_when_docs_mention_mfa_soc2_aes256_and_vulnerability_disclosure() -> None:
    docs = (
        "We support Multi-Factor Authentication (MFA) for all users. SOC2 Type II "
        "certified annually. Data is encrypted using AES-256. We maintain a public "
        "vulnerability disclosure program."
    )
    assert run_compliance_check(docs) == []


def test_no_gaps_with_the_alternate_spellings() -> None:
    docs = (
        "All logins require multi-factor authentication. ISO 27001 certified since 2022. "
        "AES 256 encryption in use. Responsible disclosure policy on our website."
    )
    assert run_compliance_check(docs) == []


def test_flags_missing_mfa() -> None:
    docs = "We use AES-256 encryption. ISO 27001 certified. Vulnerability disclosure policy."
    gaps = run_compliance_check(docs)
    assert any("mfa" in gap.lower() for gap in gaps)


def test_flags_missing_certifications() -> None:
    docs = "We support MFA. Data encrypted at rest."
    gaps = run_compliance_check(docs)
    assert any("certification" in gap.lower() for gap in gaps)


def test_flags_all_policies_when_docs_are_empty() -> None:
    assert len(run_compliance_check("")) >= 4


def test_returns_a_list_and_never_raises() -> None:
    assert isinstance(run_compliance_check("random text"), list)


# --- additions beyond the TS suite -----------------------------------------


def test_gap_count_never_exceeds_the_policy_count() -> None:
    assert len(run_compliance_check("")) == len(INTERNAL_SECURITY_POLICIES)


def test_is_deterministic_and_order_stable() -> None:
    """The gap list feeds the LLM prompt, so its order is part of the contract."""
    assert run_compliance_check("We support MFA.") == run_compliance_check("We support MFA.")
