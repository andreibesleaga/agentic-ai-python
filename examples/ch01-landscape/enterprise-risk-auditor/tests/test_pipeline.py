"""End-to-end: the real stages, the real fixtures, no key and no network.

This is the test the TypeScript suite does not have - it mocks every node or
every service, so nothing there ever runs the whole audit. Here the keyless path
IS the product, so the whole audit runs: fixture scrape -> compliance -> template
summary -> gate -> decision, both vendors, both decisions, plus the CLI itself.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from agent.graph import create_risk_graph
from agent.nodes import Services
from state import VendorRiskState, human

EXAMPLE = Path(__file__).resolve().parent.parent


def audit(vendor_url: str, approved: bool | None) -> VendorRiskState:
    graph = create_risk_graph(Services(), checkpoints={})
    halted = graph.invoke(
        VendorRiskState(
            vendor_url=vendor_url, messages=[human(f"Begin vendor risk audit for: {vendor_url}")]
        ),
        "test-thread",
    )
    assert halted.status == "awaiting_approval"
    if approved is None:
        return halted
    graph.update_state("test-thread", approved=approved)
    return graph.invoke(None, "test-thread")


def test_offline_audit_of_a_weak_vendor_flags_every_control_and_scores_high() -> None:
    final = audit("https://acme.com", approved=True)

    assert final.vendor_name == "acme.com"
    assert "Acme Corp" in (final.security_data or "")  # Firecrawl fixture -> markdown
    assert "breach" in (final.breach_news or "").lower()  # Tavily fixture
    assert len(final.compliance_gaps) == 4
    assert final.risk_score == 93  # 20 base + 4x12 gaps + 25 breach penalty
    assert final.status == "complete"
    # human + research + compliance + analysis + gate + finalize
    assert len(final.messages) == 6


def test_offline_audit_of_a_strong_vendor_finds_no_gaps_and_scores_low() -> None:
    final = audit("https://northwind-secure.example", approved=True)

    assert final.compliance_gaps == []
    assert final.risk_score == 20
    assert final.status == "complete"


def test_offline_audit_of_an_unknown_vendor_degrades_instead_of_failing() -> None:
    final = audit("https://no-fixture-for-this.example", approved=True)

    assert final.security_data == "No security docs found."
    assert len(final.compliance_gaps) == 4  # nothing proven == nothing passed
    assert final.status == "complete"


def test_rejection_path_marks_the_vendor_for_manual_review() -> None:
    final = audit("https://acme.com", approved=False)
    assert final.status == "rejected"
    assert "manual security review" in final.messages[-1].content


def test_nothing_is_finalized_without_a_decision() -> None:
    """The whole point of the gate: the audit reaches a score and then stops."""
    halted = audit("https://acme.com", approved=None)
    assert halted.status == "awaiting_approval"
    assert halted.approved is None
    assert halted.risk_score > 0


def test_every_stage_is_exercised_by_this_keyless_run() -> None:
    """Search, fetch and summary all ran for real (against fixtures/templates),
    not stubbed away - the definition of done for this example."""
    final = audit("https://acme.com", approved=True)
    assert final.breach_news  # search stage produced output
    assert final.security_data != "No security docs found."  # fetch stage produced output
    assert "Risk Score:" in final.messages[3].content  # summary stage produced output


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_cli_runs_offline_and_exits_zero(decision: str) -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(EXAMPLE / "src" / "main.py"),
            "--vendor-url",
            "https://acme.com",
            "--decision",
            decision,
            "--json",
        ],
        capture_output=True,
        text=True,
        env={"PATH": "", "HOME": str(EXAMPLE)},
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "offline (fixtures + template)" in result.stdout
    assert "Risk Score: 93/100" in result.stdout
    expected = "complete" if decision == "approve" else "rejected"
    assert f"Final status: {expected}" in result.stdout


def test_cli_rejects_an_unknown_decision() -> None:
    result = subprocess.run(
        [sys.executable, str(EXAMPLE / "src" / "main.py"), "--decision", "maybe"],
        capture_output=True,
        text=True,
        env={"PATH": "", "HOME": str(EXAMPLE)},
        timeout=60,
    )
    assert result.returncode != 0
