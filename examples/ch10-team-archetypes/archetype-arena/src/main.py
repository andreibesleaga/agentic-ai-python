"""
CLI entry point (Ch 10 runnable):

    uv run python src/main.py [hierarchical|consensus|roundrobin|blackboard|compare]

Default (no argument) runs `compare`, which prints the §10.5-style metrics
table across all four archetypes. Any other name runs that one archetype
alone over the shared ticket batch and prints its resolutions.
"""

from __future__ import annotations

import asyncio
import sys
from trace import system_clock

from archetypes.blackboard import blackboard_script, run_blackboard
from archetypes.consensus import consensus_script, run_consensus
from archetypes.hierarchical import hierarchical_script, run_hierarchical
from archetypes.round_robin import round_robin_script, run_round_robin
from compare import main as compare_main
from llm import make_llm
from metrics import MetricsCollector
from tickets import TICKETS

ARCHETYPES = {
    "hierarchical": ("hierarchical", run_hierarchical, hierarchical_script),
    "consensus": ("consensus", run_consensus, consensus_script),
    "roundrobin": ("round-robin", run_round_robin, round_robin_script),
    "blackboard": ("blackboard", run_blackboard, blackboard_script),
}


async def run_one(mode: str) -> None:
    display_name, run_fn, script_fn = ARCHETYPES[mode]
    llm = make_llm(script_fn())
    collector = MetricsCollector(display_name, system_clock)
    result = await run_fn(llm, TICKETS, collector)

    print(f"=== {display_name} ===")
    for r in result.resolutions:
        print(f"  {r.ticket_id} [{r.category}] p{r.priority} ({r.handled_by}): {r.draft_reply}")
    if result.unclaimed:
        print(f"  unclaimed: {result.unclaimed}")

    m = result.metrics
    print(
        f"  wall_ms={m.wall_ms:.1f} llm_calls={m.llm_calls} coord_calls={m.coord_calls} "
        f"tokens={m.total_tokens} resolved={m.tickets_resolved}"
    )


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "compare"
    if mode == "compare":
        compare_main()
        return
    if mode not in ARCHETYPES:
        print(f"Unknown archetype '{mode}'. Choose one of: {', '.join(ARCHETYPES)}, compare")
        sys.exit(1)
    asyncio.run(run_one(mode))


if __name__ == "__main__":
    main()
