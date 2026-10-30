"""
Per-archetype invariants (mock-driven, offline, deterministic):

- consensus: vote counting incl. a 3-way tie routed to the moderator
- round-robin: deterministic rotation T1..T4 -> W1,W2,W3,W1, no coordination calls
- blackboard: terminates on an empty board, and hard-stops at max_rounds with
  unclaimed tickets reported
- hierarchical: routes each ticket to the right specialist given scripted
  classifications, following the supervisor's category rather than the ticket text
- the ACI boundary: a stringified priority ("2") is coerced, with no retry
"""

from __future__ import annotations

import asyncio
import json
from trace import FakeClock

from agent import make_agent
from archetypes.blackboard import (
    MAX_ROUNDS,
    blackboard_script,
    blackboard_timeout_script,
    run_blackboard,
)
from archetypes.consensus import (
    consensus_script,
    consensus_tie_script,
    run_consensus,
    tally_vote,
)
from archetypes.hierarchical import hierarchical_script, run_hierarchical
from archetypes.round_robin import dispatch, round_robin_script, run_round_robin
from llm import MockLlm
from metrics import MetricsCollector
from tickets import TICKETS, Ticket, TicketResolution


def _clock() -> FakeClock:
    return FakeClock([0.0, 1.0])


# --- consensus ---------------------------------------------------------------


def test_tally_vote_majority() -> None:
    winner, counts = tally_vote(["account", "account", "billing"])
    assert winner == "account"
    assert counts == {"account": 2, "billing": 1}


def test_tally_vote_three_way_split_has_no_winner() -> None:
    winner, _ = tally_vote(["account", "technical", "billing"])
    assert winner is None


def test_consensus_breaks_three_way_tie_with_one_moderator_call() -> None:
    ticket = Ticket(id="T9", text="ambiguous ticket")
    llm = MockLlm(consensus_tie_script(ticket))
    metrics = MetricsCollector("consensus", _clock())
    result = asyncio.run(run_consensus(llm, [ticket], metrics))
    assert result.resolutions[0].category == "technical"
    assert metrics.snapshot().coord_calls == 1


def test_consensus_majority_path_needs_no_moderator() -> None:
    llm = MockLlm(consensus_script())
    metrics = MetricsCollector("consensus", _clock())
    result = asyncio.run(run_consensus(llm, TICKETS, metrics))
    assert len(result.resolutions) == 4
    assert metrics.snapshot().coord_calls == 0
    by_id = {r.ticket_id: r for r in result.resolutions}
    assert by_id["T4"].category == "retention"  # T4: 2-1 retention wins


# --- round-robin ---------------------------------------------------------------


def test_round_robin_rotation_is_deterministic() -> None:
    assignments = dispatch(TICKETS, 3)
    assert [a.worker for a in assignments] == [0, 1, 2, 0]  # W1, W2, W3, W1


def test_round_robin_resolves_all_tickets_with_zero_coordination_calls() -> None:
    llm = MockLlm(round_robin_script())
    metrics = MetricsCollector("round-robin", _clock())
    result = asyncio.run(run_round_robin(llm, TICKETS, metrics))
    assert {r.ticket_id for r in result.resolutions} == {"T1", "T2", "T3", "T4"}
    assert metrics.snapshot().coord_calls == 0


# --- blackboard ---------------------------------------------------------------


def test_blackboard_terminates_when_board_empties() -> None:
    llm = MockLlm(blackboard_script())
    metrics = MetricsCollector("blackboard", _clock())
    result = asyncio.run(run_blackboard(llm, TICKETS, metrics))
    assert result.unclaimed == []
    assert len(result.resolutions) == 4


def test_blackboard_hard_stops_at_max_rounds_and_reports_unclaimed() -> None:
    ticket_ids = [t.id for t in TICKETS]
    llm = MockLlm(blackboard_timeout_script(ticket_ids))
    metrics = MetricsCollector("blackboard", _clock())
    result = asyncio.run(run_blackboard(llm, TICKETS, metrics))
    assert sorted(result.unclaimed) == sorted(ticket_ids)
    assert result.resolutions == []
    # Exactly MAX_ROUNDS rounds' worth of (pure coordination) bid calls, no resolves.
    assert metrics.snapshot().coord_calls == MAX_ROUNDS * 4
    assert metrics.snapshot().resolve_calls == 0


# --- hierarchical ---------------------------------------------------------------


def test_hierarchical_routing_follows_the_supervisor_classification_not_the_ticket_text() -> None:
    # The supervisor deliberately files T1 (a password ticket) as billing.
    script = [
        json.dumps({"category": "billing", "priority": 2}),
        json.dumps(
            {"ticket_id": "T1", "category": "billing", "priority": 2, "draft_reply": "routed"}
        ),
        json.dumps({"approved": True}),
    ]
    metrics = MetricsCollector("hierarchical", _clock())
    result = asyncio.run(run_hierarchical(MockLlm(script), [TICKETS[0]], metrics))
    assert result.resolutions[0].handled_by == "billing-specialist"
    assert result.resolutions[0].category == "billing"


def test_hierarchical_routes_each_ticket_to_the_matching_specialist() -> None:
    llm = MockLlm(hierarchical_script())
    metrics = MetricsCollector("hierarchical", _clock())
    result = asyncio.run(run_hierarchical(llm, TICKETS, metrics))
    handled_by = {r.ticket_id: r.handled_by for r in result.resolutions}
    assert handled_by == {
        "T1": "account-specialist",
        "T2": "tech-specialist",
        "T3": "billing-specialist",
        "T4": "retention-specialist",
    }
    # Supervisor participates in every ticket: classify + QA = 2 coord calls each.
    assert metrics.snapshot().coord_calls == 2 * 4


# --- ACI boundary coercion (live-robustness regression) -------------------------


def test_a_stringified_priority_passes_the_closed_1_2_3_schema_in_one_call() -> None:
    # Live models occasionally stringify numeric fields; TicketResolution
    # coerces a digit-string priority before the Literal[1, 2, 3] check.
    llm = MockLlm(
        ['{"ticket_id":"T1","category":"account","priority":"2","draft_reply":"Reset link sent."}']
    )
    agent = make_agent("coercion-probe", "irrelevant", llm)
    result = asyncio.run(agent.ask("resolve T1", TicketResolution))
    assert result.calls == 1  # no retry needed: coercion handled it
    assert result.value.priority == 2
