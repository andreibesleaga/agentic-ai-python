"""The supervisor: LLM routing when a model answers, keyword routing when it
does not, and one end-to-end transcript asserted line for line.

The TypeScript counterpart is `supervisor-graph.test.ts`, which drives the
LangGraph `StateGraph` with a mocked LLM and mocked MCP tools and asserts the
graph reached `resolved` with the right `domain`. Same claims here, against
plain objects.
"""

from __future__ import annotations

import pytest
from llm import OfflineLlm
from main import build_workers
from routing import route_by_keywords
from supervisor import LLM_ROUTE_CONFIDENCE, Supervisor

CRACKED = "My laptop screen is cracked"
REFUND = "I want a refund for my last order"


class FakeLlm:
    """One canned answer per call. The first call is always the supervisor's
    routing question, so `FakeLlm("billing")` scripts the route and leaves the
    worker on its offline wording."""

    live = True

    def __init__(self, *answers: str | None) -> None:
        self.answers = list(answers)
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> str | None:
        self.calls.append((system, user))
        return self.answers.pop(0) if self.answers else None


def make_supervisor(llm: object) -> Supervisor:
    return Supervisor(build_workers(llm), llm)  # type: ignore[arg-type]


# --- routing ---------------------------------------------------------------


@pytest.mark.parametrize("domain", ["billing", "technical", "triage"])
def test_the_model_decides_the_route_when_it_answers(domain: str) -> None:
    llm = FakeLlm(domain)
    decision = make_supervisor(llm).route(CRACKED)

    assert decision.domain == domain
    assert decision.source == "llm"
    assert decision.confidence == LLM_ROUTE_CONFIDENCE
    assert 'Customer message: "My laptop screen is cracked"' in llm.calls[0][1]


def test_the_model_overrides_the_keyword_table() -> None:
    """The keywords say technical; the model says billing; the model wins."""
    assert route_by_keywords(CRACKED).domain == "technical"
    assert make_supervisor(FakeLlm("billing")).route(CRACKED).domain == "billing"


@pytest.mark.parametrize("answer", ["billing.", '"BILLING"', " billing \n"])
def test_a_noisy_answer_is_still_a_domain(answer: str) -> None:
    assert make_supervisor(FakeLlm(answer)).route(REFUND).source == "llm"


@pytest.mark.parametrize("answer", ["hardware", "faq", "I think this is a billing issue", ""])
def test_an_unusable_answer_falls_back_to_the_keyword_table(answer: str) -> None:
    decision = make_supervisor(FakeLlm(answer)).route(CRACKED)

    assert decision.source == "keywords"
    assert decision.domain == "technical"


def test_no_key_means_the_keyword_table_decides_everything() -> None:
    decision = make_supervisor(OfflineLlm()).route(CRACKED)

    assert decision.source == "keywords"
    assert decision.domain == "technical"


# --- dispatch --------------------------------------------------------------


@pytest.mark.parametrize(
    ("message", "expected_agent"),
    [
        (REFUND, "Billing Specialist"),
        (CRACKED, "Technical Specialist"),
        ("What's my warranty status?", "Triage Specialist"),
        ("hello there", "Triage Specialist"),
    ],
)
def test_each_route_reaches_its_specialist(message: str, expected_agent: str) -> None:
    transcript = make_supervisor(OfflineLlm()).handle("CLT-001", message)
    assert transcript.reply.agent_name == expected_agent


def test_the_handoff_line_names_the_domain_like_the_typescript_original() -> None:
    transcript = make_supervisor(OfflineLlm()).handle("CLT-001", CRACKED)
    assert transcript.handoff == "I'll connect you to our Technical specialist..."


# --- end to end ------------------------------------------------------------


def test_end_to_end_transcript_offline() -> None:
    transcript = make_supervisor(OfflineLlm()).handle("CLT-001", REFUND)

    assert transcript.lines() == [
        "Customer (CLT-001): I want a refund for my last order",
        "",
        "[Supervisor] route: billing (confidence 0.80, via keywords - matched refund, order)",
        "[Supervisor] I'll connect you to our Billing specialist...",
        "[Billing Specialist] tool lookup_orders(client_id='CLT-001') -> 3 order(s)",
        "[Billing Specialist] tool check_refund_eligibility(order_id=15) -> "
        "Order delivered — eligible for full refund",
        "[Billing Specialist] Your refund of $49.99 for order #15 is pending manager approval.",
        "[Billing Specialist] action: Identified order #15",
        "[Billing Specialist] action: Eligibility: Yes",
        "[Billing Specialist] action: Pending manager approval",
        "[Supervisor] resolution: pending manager approval",
    ]


def test_end_to_end_transcript_is_deterministic() -> None:
    supervisor = make_supervisor(OfflineLlm())
    assert supervisor.handle("CLT-001", REFUND).lines() == supervisor.handle(
        "CLT-001", REFUND
    ).lines()


def test_a_resolved_ticket_says_so() -> None:
    lines = make_supervisor(OfflineLlm()).handle("CLT-001", "hello there").lines()

    assert lines[2] == (
        "[Supervisor] route: triage (confidence 0.30, via keywords - no routing keyword matched)"
    )
    assert lines[-1] == "[Supervisor] resolution: resolved"


def test_a_scripted_live_run_changes_the_prose_but_not_the_decisions() -> None:
    """Routing answer, then the worker's phrasing - the two model calls a live
    run makes. The tool calls and the approval flag must not move."""
    llm = FakeLlm("billing", "Your refund is with a manager.")
    live = make_supervisor(llm).handle("CLT-001", REFUND)
    offline = make_supervisor(OfflineLlm()).handle("CLT-001", REFUND)

    assert len(llm.calls) == 2
    assert live.reply.text == "Your refund is with a manager."
    assert live.reply.tool_calls == offline.reply.tool_calls
    assert live.reply.actions_taken == offline.reply.actions_taken
    assert live.reply.requires_human_approval == offline.reply.requires_human_approval
