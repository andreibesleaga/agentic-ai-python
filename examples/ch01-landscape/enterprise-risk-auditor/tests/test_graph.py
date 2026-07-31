"""Pipeline routing + HITL resume - a translation of `tests/graph.test.ts`.

The TS suite mocks every node so that routing and resume are what is under test,
and asserts exact message counts to catch the quadratic-duplication regression.
Same here: `STUB_STAGES` replaces the four stages with delta-only stubs, and the
counts are asserted to the message.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from agent.graph import END, RiskGraph, apply_delta, create_risk_graph, route_approval
from agent.nodes import Services
from state import VendorRiskState, ai, human

# Each stub returns ONLY its delta message (matching the real nodes); the
# reducer accumulates.
STUB_STAGES: tuple[tuple[str, Any], ...] = (
    (
        "research",
        lambda _s, _svc: {
            "security_data": "MFA supported. SOC2 certified.",
            "breach_news": "No breaches.",
            "vendor_name": "acme.com",
            "status": "rag_check",
            "messages": [ai("Research done.")],
        },
    ),
    (
        "compliance",
        lambda _s, _svc: {
            "compliance_gaps": [],
            "status": "analyzing",
            "messages": [ai("Compliance done.")],
        },
    ),
    (
        "analyze",
        lambda _s, _svc: {
            "risk_score": 25,
            "status": "complete",
            "messages": [ai("Analysis done.")],
        },
    ),
    (
        "approval_gate",
        lambda _s, _svc: {
            "status": "awaiting_approval",
            "messages": [ai("Awaiting CISO approval.")],
        },
    ),
)


class StubGraph(RiskGraph):
    STAGES = STUB_STAGES


INITIAL_STATE = VendorRiskState(
    vendor_url="https://acme.com",
    messages=[human("Start audit")],
)


@pytest.fixture
def graph() -> StubGraph:
    """A fresh graph with its OWN checkpoint store - no cross-test bleed."""
    return StubGraph(services=Services(), checkpoints={})


# --- ported from tests/graph.test.ts ----------------------------------------


def test_builds_without_throwing() -> None:
    assert create_risk_graph(checkpoints={}) is not None


def test_first_invocation_interrupts_at_awaiting_approval(graph: StubGraph) -> None:
    result = graph.invoke(INITIAL_STATE, "t1")
    assert result.status == "awaiting_approval"


def test_accumulates_exactly_one_message_per_node(graph: StubGraph) -> None:
    result = graph.invoke(INITIAL_STATE, "t2")
    # 1 initial human + research + compliance + analyze + approval_gate = 5.
    assert len(result.messages) == 5


def test_resume_routes_to_complete_when_the_ciso_approves(graph: StubGraph) -> None:
    calls: list[str] = []
    graph.STAGES = tuple(
        (name, _counting(name, node, calls)) for name, node in STUB_STAGES
    )

    graph.invoke(INITIAL_STATE, "t3")
    assert calls.count("research") == 1

    graph.update_state("t3", approved=True)
    result = graph.invoke(None, "t3")

    assert result.status == "complete"
    # research/compliance/analysis are NOT re-executed on resume.
    assert calls.count("research") == 1
    # 5 pre-approval messages + 1 finalize = 6, no re-accumulation.
    assert len(result.messages) == 6


def test_resume_routes_to_rejected_when_the_ciso_rejects(graph: StubGraph) -> None:
    graph.invoke(INITIAL_STATE, "t4")
    graph.update_state("t4", approved=False)
    result = graph.invoke(None, "t4")
    assert result.status == "rejected"
    assert len(result.messages) == 6


def _counting(name: str, node: Any, calls: list[str]) -> Any:
    def wrapped(state: VendorRiskState, services: Services) -> dict[str, Any]:
        calls.append(name)
        return node(state, services)

    return wrapped


# --- routing + reducer, directly --------------------------------------------


@pytest.mark.parametrize(
    ("approved", "expected"),
    [(True, "finalize"), (False, "reject"), (None, END)],
)
def test_route_approval(approved: bool | None, expected: str) -> None:
    assert route_approval(replace(INITIAL_STATE, approved=approved)) == expected


def test_resume_without_a_decision_is_a_no_op(graph: StubGraph) -> None:
    """Belt-and-braces: even if something resumed the thread with no decision
    recorded, nothing is finalized."""
    halted = graph.invoke(INITIAL_STATE, "t5")
    resumed = graph.invoke(None, "t5")
    assert resumed.status == "awaiting_approval"
    assert len(resumed.messages) == len(halted.messages)


def test_resuming_an_unknown_thread_raises(graph: StubGraph) -> None:
    with pytest.raises(KeyError):
        graph.invoke(None, "never-started")
    with pytest.raises(KeyError):
        graph.update_state("never-started", approved=True)


def test_invoke_does_not_mutate_the_state_it_was_given(graph: StubGraph) -> None:
    before = replace(INITIAL_STATE, messages=list(INITIAL_STATE.messages))
    graph.invoke(INITIAL_STATE, "t6")
    assert before == INITIAL_STATE


def test_apply_delta_concatenates_messages_and_overwrites_everything_else() -> None:
    state = VendorRiskState(vendor_url="https://acme.com", messages=[human("a")], risk_score=0)
    merged = apply_delta(state, {"risk_score": 72, "messages": [ai("b")]})
    assert merged.risk_score == 72
    assert [m.content for m in merged.messages] == ["a", "b"]
    assert state.risk_score == 0  # original untouched
    assert len(state.messages) == 1


def test_the_module_level_checkpoint_store_is_shared_across_graphs() -> None:
    """The TypeScript version keeps a module-level MemorySaver so the two API
    routes see the same threads; the default store here does the same."""
    from agent.graph import CHECKPOINTS

    CHECKPOINTS.clear()
    try:
        StubGraph(services=Services()).invoke(
            INITIAL_STATE, "shared"
        )
        other = StubGraph(services=Services())
        other.update_state("shared", approved=True)
        assert other.invoke(None, "shared").status == "complete"
    finally:
        CHECKPOINTS.clear()
