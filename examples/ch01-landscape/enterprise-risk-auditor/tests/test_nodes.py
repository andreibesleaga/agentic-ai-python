"""Stage functions - a translation of `tests/nodes.test.ts`.

Same cases, same assertions. Where the TS suite calls `vi.mock('../lib/...')`,
this port passes a `Services` bundle of stubs - the seams are parameters, so
nothing needs patching.
"""

from __future__ import annotations

from dataclasses import replace

import pytest
from agent.nodes import (
    Services,
    analysis_node,
    approval_gate_node,
    compliance_node,
    finalize_node,
    reject_node,
    research_node,
)
from services.auditor import Intelligence
from state import VendorRiskState, human


class StubLlm:
    live = False

    def __init__(self, text: str) -> None:
        self.text = text
        self.calls: list[tuple[list[str], str | None]] = []

    def summarize(self, compliance_gaps: list[str], breach_news: str | None) -> str:
        self.calls.append((list(compliance_gaps), breach_news))
        return self.text


DEFAULT_SUMMARY = (
    "Risk Score: 72. The vendor has moderate exposure due to unclear MFA documentation."
)


def make_services(text: str = DEFAULT_SUMMARY) -> Services:
    return Services(
        gather=lambda _url: Intelligence(
            docs="MFA supported. SOC2 certified.", news="No breaches found."
        ),
        compliance=lambda _docs: ["MFA implementation not explicitly mentioned in security docs."],
        llm=StubLlm(text),
    )


BASE_STATE = VendorRiskState(
    vendor_url="https://acme.com",
    messages=[human("Start audit")],
)


# --- researchNode -----------------------------------------------------------


def test_research_sets_security_data_breach_news_vendor_name_and_status() -> None:
    result = research_node(BASE_STATE, make_services())
    assert "MFA" in result["security_data"]
    assert "No breaches" in result["breach_news"]
    assert result["vendor_name"] == "acme.com"
    assert result["status"] == "rag_check"


def test_research_returns_exactly_one_delta_message() -> None:
    """The `messages` channel reducer accumulates, so each node must return ONLY
    its own new message. Returning [*state.messages, msg] here would duplicate
    the history quadratically - lock it to exactly 1."""
    state = replace(BASE_STATE, messages=[human("a"), human("b"), human("c")])
    assert len(research_node(state, make_services())["messages"]) == 1


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://acme.com", "acme.com"),
        ("http://acme.com/", "acme.com"),
        ("https://acme.com/", "acme.com"),
        ("acme.com", "acme.com"),
    ],
)
def test_research_strips_the_scheme_and_trailing_slash(url: str, expected: str) -> None:
    state = replace(BASE_STATE, vendor_url=url)
    assert research_node(state, make_services())["vendor_name"] == expected


# --- complianceNode ---------------------------------------------------------


def test_compliance_returns_gaps_and_sets_status_to_analyzing() -> None:
    state = replace(BASE_STATE, security_data="MFA supported.")
    result = compliance_node(state, make_services())
    assert len(result["compliance_gaps"]) == 1
    assert result["status"] == "analyzing"


def test_compliance_returns_exactly_one_delta_message() -> None:
    state = replace(BASE_STATE, security_data="MFA supported.", messages=[human("a"), human("b")])
    assert len(compliance_node(state, make_services())["messages"]) == 1


def test_compliance_reads_missing_security_data_as_empty_docs() -> None:
    seen: list[str] = []
    services = replace(make_services(), compliance=lambda docs: seen.append(docs) or [])
    compliance_node(BASE_STATE, services)
    assert seen == [""]


# --- analysisNode -----------------------------------------------------------


def test_analysis_extracts_numeric_risk_score_72_from_llm_text() -> None:
    state = replace(BASE_STATE, compliance_gaps=["MFA unclear"], breach_news="None.")
    result = analysis_node(state, make_services())
    assert result["risk_score"] == 72
    assert result["status"] == "complete"


def test_analysis_clamps_the_score_to_0_100() -> None:
    state = replace(BASE_STATE, compliance_gaps=[], breach_news="")
    result = analysis_node(state, make_services("Risk Score: 999 - extreme risk."))
    assert result["risk_score"] <= 100


def test_analysis_defaults_to_50_when_no_integer_is_present() -> None:
    result = analysis_node(BASE_STATE, make_services("The vendor looks broadly acceptable."))
    assert result["risk_score"] == 50


def test_analysis_returns_exactly_one_delta_message() -> None:
    state = replace(
        BASE_STATE,
        compliance_gaps=["MFA unclear"],
        breach_news="None.",
        messages=[human("a"), human("b")],
    )
    assert len(analysis_node(state, make_services())["messages"]) == 1


def test_analysis_passes_the_gaps_and_the_news_to_the_llm() -> None:
    services = make_services()
    state = replace(BASE_STATE, compliance_gaps=["MFA unclear"], breach_news="Nothing found.")
    analysis_node(state, services)
    assert services.llm.calls == [(["MFA unclear"], "Nothing found.")]


# --- approvalGateNode -------------------------------------------------------


def test_approval_gate_sets_status_to_awaiting_approval() -> None:
    state = replace(BASE_STATE, risk_score=72, status="complete")
    assert approval_gate_node(state, make_services())["status"] == "awaiting_approval"


def test_approval_gate_includes_the_risk_score_in_the_message() -> None:
    state = replace(BASE_STATE, risk_score=72, status="complete")
    result = approval_gate_node(state, make_services())
    assert "72" in result["messages"][-1].content


def test_approval_gate_returns_exactly_one_delta_message() -> None:
    state = replace(
        BASE_STATE, risk_score=72, status="complete", messages=[human("a"), human("b")]
    )
    assert len(approval_gate_node(state, make_services())["messages"]) == 1


# --- terminals --------------------------------------------------------------


def test_finalize_and_reject_set_their_statuses_and_one_message_each() -> None:
    services = make_services()
    finalized = finalize_node(BASE_STATE, services)
    rejected = reject_node(BASE_STATE, services)
    assert finalized["status"] == "complete"
    assert rejected["status"] == "rejected"
    assert len(finalized["messages"]) == len(rejected["messages"]) == 1
    assert "approved" in finalized["messages"][0].content.lower()
    assert "rejected" in rejected["messages"][0].content.lower()


def test_no_node_mutates_the_state_it_was_given() -> None:
    """Nodes are delta producers; the reducer in graph.py owns all merging."""
    services = make_services()
    before = replace(BASE_STATE, messages=list(BASE_STATE.messages))
    for node in (research_node, compliance_node, analysis_node, approval_gate_node):
        node(BASE_STATE, services)
    assert before == BASE_STATE
