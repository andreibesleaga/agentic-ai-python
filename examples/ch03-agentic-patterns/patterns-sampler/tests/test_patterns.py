"""One deterministic invariant per pattern (mirrors the TS `patterns.test.ts`
invariants)."""

from __future__ import annotations

import asyncio

from llm import MockLlm
from patterns import p01_five_step_loop as p01
from patterns import p02_reflection as p02
from patterns import p03_tool_use as p03
from patterns import p04_planning_dag as p04
from patterns import p05_supervisor_team as p05
from patterns import p06_evaluator_optimizer as p06
from patterns import p07_dynamic_routing as p07
from patterns import p08_handoff_swarm as p08


def test_p01_terminates_all_clean_within_iteration_budget() -> None:
    result = p01.run(MockLlm(list(p01.SCRIPT)))
    assert result.data["clean"] is True
    assert result.data["iterations"] <= 10


def test_p01_apply_action_cleans_only_dirty_cells_pure_helper() -> None:
    env = p01.Env(pos=1, dirty=[False, True, False])
    assert "cleaned 1" in p01.apply_action(env, "clean")
    assert p01.is_done(env) is True


def test_p02_returns_at_score_at_or_above_threshold() -> None:
    result = p02.run(MockLlm(list(p02.SCRIPT)))
    assert result.data["hitThreshold"] is True
    assert result.data["final"]


def test_p02_best_of_n_returned_when_cap_hit() -> None:
    # Never crosses the threshold -> the pass cap is hit -> best-of-N fallback.
    script = [
        "draft one",
        '{"score":40,"notes":"weak"}',
        "draft two",
        '{"score":70,"notes":"better"}',
        "draft three",
        '{"score":65,"notes":"worse than draft two"}',
    ]
    result = p02.run(MockLlm(script))
    assert result.data["hitThreshold"] is False
    assert result.data["final"] == "draft two"  # highest score (70) of the three


def test_p03_invalid_args_fed_back_then_valid_retry_succeeds() -> None:
    result = p03.run(MockLlm(list(p03.SCRIPT)))
    assert result.data["sawError"] is True
    assert result.data["toolCalls"] == 2
    assert "2116800" in result.data["answer"]


def test_p03_call_tool_rejects_mistyped_args_and_runs_valid_ones_pure_boundary() -> None:
    bad = p03.call_tool("convert_units", {"weeks": "3.5"})
    assert bad.is_error is True
    good = p03.call_tool("convert_units", {"weeks": 3.5})
    assert good.is_error is False
    # Python renders the float as "2116800.0"; JavaScript's String() gives "2116800".
    assert good.value == "2116800.0"


def test_p04_topological_order_and_exactly_one_replan() -> None:
    result = asyncio.run(p04.run(MockLlm(list(p04.SCRIPT))))
    order = result.data["order"]
    assert order.index("D") > max(order.index("A"), order.index("B"), order.index("C"))
    assert result.data["replans"] == 1


def test_p04_ready_set_only_returns_steps_whose_deps_are_done_pure() -> None:
    steps = [
        p04.PlanStep(id="A", deps=[], kind="flights"),
        p04.PlanStep(id="D", deps=["A"], kind="itinerary-outdoor"),
    ]
    assert [s.id for s in p04.ready_set(steps, set())] == ["A"]
    assert [s.id for s in p04.ready_set(steps, {"A"})] == ["D"]


def test_p05_all_three_roles_called_and_three_bullets() -> None:
    result = p05.run(MockLlm(list(p05.SCRIPT)))
    assert result.data["rolesCalled"] == ["researcher", "writer", "editor"]
    assert len(result.data["bullets"]) == 3


def test_p06_oscillation_stops_loop_and_returns_best_draft() -> None:
    script = [
        "gen1",
        '{"score":80,"rubric":{"concise":true,"mentionsCoding":true,"humor":false},"notes":"n1"}',
        "gen2",
        '{"score":70,"rubric":{"concise":true,"mentionsCoding":true,"humor":false},"notes":"n2"}',
        "gen3",
        '{"score":60,"rubric":{"concise":true,"mentionsCoding":true,"humor":false},"notes":"n3"}',
    ]
    result = p06.run(MockLlm(script))
    assert result.data["stoppedOnOscillation"] is True
    assert result.data["accepted"] is False
    assert result.data["final"] == "gen1"  # highest score (80) of the three


def test_p06_accepts_at_threshold_with_default_script() -> None:
    result = p06.run(MockLlm(list(p06.SCRIPT)))
    assert result.data["accepted"] is True
    assert result.data["final"] == "Hydrate. Compile. Repeat."


def test_p07_routes_all_three_difficulties_and_reports_three_rows() -> None:
    result = p07.run(MockLlm(list(p07.SCRIPT)))
    rows = result.data["rows"]
    assert len(rows) == 3
    assert {row.difficulty for row in rows} == {"trivial", "standard", "hard"}


def test_p07_route_for_maps_each_difficulty_to_a_distinct_tier_pure() -> None:
    tiers = {p07.route_for("trivial"), p07.route_for("standard"), p07.route_for("hard")}
    assert len(tiers) == 3


def test_p08_handoff_chain_sales_tech_billing_and_pingpong_blocked() -> None:
    result = p08.run(MockLlm(list(p08.SCRIPT)))
    assert result.data["turnHistory"][:3] == ["sales", "tech", "billing"]
    assert result.data["blockedAttempts"] >= 1


def test_p08_ping_pong_guard_pure_helper() -> None:
    assert p08.is_ping_pong_blocked("tech", ["sales", "tech"]) is True
    assert p08.is_ping_pong_blocked("sales", ["tech", "billing"]) is False
