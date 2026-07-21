# Chapter 3 — Agentic Design Patterns (Python)

Python replica of Chapter 3 of *Agentic AI Architectures: Multi-Agent System Patterns with TypeScript*.

The chapter's core idea: **quality is in the workflow, not the model** — the loop around the LLM (retry, call a tool, critique, stop) is what makes it reliable. This directory ships a runnable sampler of the chapter's core patterns; the full theory lives in the book chapter and the [TypeScript original](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch03-agentic-patterns).

## Runnable: [`patterns-sampler/`](patterns-sampler/)

Eight minimal, self-contained demos — one per core pattern. Zero framework: the `openai` package pointed at OpenRouter plus a small `Llm` seam, so the loop being taught stays fully visible. Offline-deterministic by default (scripted mock, no API key); live with `OPENROUTER_API_KEY`.

```bash
# from the repo root
uv run python examples/ch03-agentic-patterns/patterns-sampler/src/main.py     # all 8 demos
uv run python examples/ch03-agentic-patterns/patterns-sampler/src/main.py 06  # just one
uv run pytest examples/ch03-agentic-patterns/patterns-sampler/tests -q        # offline tests
```

| # | Pattern | § | Demo | Scenario |
| - | ------- | - | ---- | -------- |
| 1 | Five-Step Loop | 3.2.1 | `p01_five_step_loop.py` | Robot vacuum: scan → think → act → learn until the corridor is clean |
| 2 | Reflection | 3.3.1 | `p02_reflection.py` | Draft → critic scores against a rubric → revise; best-of-N fallback |
| 3 | Tool Use & ACI | 3.3.2 | `p03_tool_use.py` | Schema-validated tools; an invalid call's typed error is fed back |
| 4 | Planning (plan-as-DAG) | 3.3.3 | `p04_planning_dag.py` | Trip brief: parallel independent steps, one surprise-triggered replan |
| 5 | Multi-Agent (vertical) | 3.3.4 | `p05_supervisor_team.py` | Supervisor delegates researcher → writer → editor |
| 6 | Evaluator-Optimizer | 3.4.1 | `p06_evaluator_optimizer.py` | Separate generator/evaluator models, itemised rubric, oscillation stop |
| 7 | Dynamic Routing | 3.4.2 | `p07_dynamic_routing.py` | Cheap classifier routes trivial/standard/hard tasks to model tiers |
| 8 | Handoff / Swarm | 3.4.3 | `p08_handoff_swarm.py` | Sales → tech → billing handoffs with state and a ping-pong guard |

See the [sampler README](patterns-sampler/README.md) for per-pattern use cases and the *Simplifications vs the TypeScript version* list.

## See also

- [`../ch10-team-archetypes/`](../ch10-team-archetypes/) — the four multi-agent topologies compared on one workload.
- Chapter 12 (MCP) standardises the Tool Use boundary; Chapter 11 (A2A) standardises cross-org Handoff; Chapter 17 composes Planning + Multi-Agent + Tool Use at production shape (`langgraph`).
