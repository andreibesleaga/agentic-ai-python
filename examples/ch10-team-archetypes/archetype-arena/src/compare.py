"""
Runs all four archetypes on the same ticket batch with fresh metrics
collectors and prints the §10.5-style comparison table (Ch 10 runnable).
"""

from __future__ import annotations

import asyncio
from trace import system_clock

from archetypes.blackboard import blackboard_script, run_blackboard
from archetypes.consensus import consensus_script, run_consensus
from archetypes.hierarchical import hierarchical_script, run_hierarchical
from archetypes.round_robin import round_robin_script, run_round_robin
from llm import make_llm
from metrics import Metrics, MetricsCollector
from tickets import TICKETS

RUNS = (
    ("hierarchical", run_hierarchical, hierarchical_script),
    ("consensus", run_consensus, consensus_script),
    ("round-robin", run_round_robin, round_robin_script),
    ("blackboard", run_blackboard, blackboard_script),
)

CLOSING_NOTE = """
Mapping to §10.4: hierarchical -> debuggable (a single supervisor owns every
decision and is easy to audit); consensus -> contested-ticket accuracy (the
majority vote costs ~3x the tokens per ticket, paid for T4's judgment call);
round-robin -> throughput (zero coordination LLM calls, cheapest dispatch,
at the cost of no specialisation); blackboard -> emergent fit (bidding lets
specialists self-select, at the cost of needing a hard max_rounds stop).

To extend this into the full §10.5 empirical comparison protocol: repeat each
run N trials and average the metrics above, add a workload with a strict
ordering dependency (a ticket that references an earlier one's resolution) to
separate the archetypes further, and add an LLM-as-judge pass over each
draft_reply to score quality alongside the mechanical metrics captured here.
""".strip()


async def run_compare() -> list[Metrics]:
    results: list[Metrics] = []
    for name, run_fn, script_fn in RUNS:
        llm = make_llm(script_fn())
        collector = MetricsCollector(name, system_clock)
        result = await run_fn(llm, TICKETS, collector)
        results.append(result.metrics)
    return results


def render_table(rows: list[Metrics]) -> str:
    header = "| Archetype    | wall ms | LLM calls | coord calls | tokens | tickets resolved |"
    sep = "| ------------ | ------- | --------- | ----------- | ------ | ---------------- |"
    lines = [header, sep]
    for m in rows:
        lines.append(
            f"| {m.archetype:<12} | {m.wall_ms:7.1f} | {m.llm_calls:9d} | "
            f"{m.coord_calls:11d} | {m.total_tokens:6d} | {m.tickets_resolved:16d} |"
        )
    return "\n".join(lines)


def main() -> None:
    results = asyncio.run(run_compare())
    print(render_table(results))
    print()
    print(CLOSING_NOTE)


if __name__ == "__main__":
    main()
