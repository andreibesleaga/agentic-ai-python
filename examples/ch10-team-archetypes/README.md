# Chapter 10 — Team Archetypes (Python)

Python replica of Chapter 10 of *Agentic AI Architectures: Multi-Agent System Patterns with TypeScript*.

The chapter's central move: **pick the topology to match the workload, not the other way round.** This directory ships a runnable arena that materialises the four canonical multi-agent topologies side by side; the full theory (§10.2 enterprise architectures, §10.3 routing layers and SLM swarms, §10.5 comparison protocol) lives in the book chapter and the [TypeScript original](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch10-team-archetypes).

## Runnable: [`archetype-arena/`](archetype-arena/)

One shared workload — four support tickets, each chosen to favor a different topology — run through **all four archetypes**, with a per-run metrics table (wall-clock, LLM calls, coordination calls, tokens, tickets resolved) so §10.4's "no archetype dominates" claim is measured, not asserted. Zero framework; offline-deterministic by default, live with `OPENROUTER_API_KEY`.

```bash
# from the repo root
uv run python examples/ch10-team-archetypes/archetype-arena/src/main.py            # compare all four
uv run python examples/ch10-team-archetypes/archetype-arena/src/main.py consensus  # one archetype
uv run pytest examples/ch10-team-archetypes/archetype-arena/tests -q               # offline tests
```

| Archetype | § | Demo | Strengths | Weaknesses |
| --------- | - | ---- | --------- | ---------- |
| **Hierarchical / Boss-Worker** | 10.1 | `hierarchical.py` | Easy to debug/secure; one arbitration point | Supervisor is bottleneck + single point of failure |
| **Consensus / Voting** | 10.1 | `consensus.py` | Robust to single-agent error | Token-expensive (measured: ~3× calls); ties need a moderator |
| **Round-Robin / Dispatcher** | 10.1 | `round_robin.py` | Even load, cheap to scale, zero-cost dispatch | No shared state, no specialisation |
| **Peer-to-Peer / Blackboard** | 10.1 | `blackboard.py` | Emergent task-fit via confidence bidding | Hard to terminate — needs a hard round cap |

The arena doubles as a miniature **§10.5 empirical comparison protocol**. See the [arena README](archetype-arena/README.md) for the metrics-column glossary and the *Simplifications vs the TypeScript version* list.

## Production-scale materialisations (TypeScript repo)

Hierarchical: ch01 `customer-support` · Kanban+HITL: ch08 `multi-agent-etl` · distributed actor-mesh: ch09 `kaiban-distributed` · A2A cross-org handoff: ch11 `concierge-vendor`.
