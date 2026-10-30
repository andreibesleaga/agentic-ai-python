"""
Mock-driven end-to-end: all four archetypes complete, the table has 4 rows,
every ticket is resolved, and consensus records >= 3x hierarchical's
per-ticket resolution calls (the chapter's stated ~3x token-cost weakness,
measured mechanically).
"""

from __future__ import annotations

import asyncio

from compare import RUNS, render_table, run_compare


def test_compare_has_one_row_per_archetype_with_full_resolution() -> None:
    results = asyncio.run(run_compare())
    assert len(results) == 4
    by_name = {m.archetype: m for m in results}
    assert set(by_name) == {"hierarchical", "consensus", "round-robin", "blackboard"}
    for m in results:
        assert m.tickets_resolved == 4


def test_consensus_costs_at_least_three_times_hierarchical_resolution_calls() -> None:
    results = asyncio.run(run_compare())
    by_name = {m.archetype: m for m in results}
    hierarchical_resolve_calls = by_name["hierarchical"].resolve_calls
    consensus_resolve_calls = by_name["consensus"].resolve_calls
    assert consensus_resolve_calls >= 3 * hierarchical_resolve_calls


def test_render_table_has_a_header_and_four_data_rows() -> None:
    results = asyncio.run(run_compare())
    table = render_table(results)
    lines = table.splitlines()
    assert len(lines) == 2 + 4  # header + separator + one row per archetype
    assert "Archetype" in lines[0]


def test_runs_tuple_lists_all_four_archetypes_in_report_order() -> None:
    assert [name for name, _, _ in RUNS] == [
        "hierarchical",
        "consensus",
        "round-robin",
        "blackboard",
    ]


def test_round_robin_has_zero_coordination_calls_hierarchical_and_blackboard_have_many() -> None:
    results = asyncio.run(run_compare())
    by_name = {m.archetype: m for m in results}
    assert by_name["round-robin"].coord_calls == 0
    assert by_name["hierarchical"].coord_calls > 0
    assert by_name["blackboard"].coord_calls > 0
