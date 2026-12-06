# Archetype Arena — Product Design

> Companion document for **Chapter 10 §10.4/§10.5** of *Agentic AI Architectures* — Python replica of the TypeScript original at [`agentic-ai-architectures/examples/ch10-team-archetypes/archetype-arena`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch10-team-archetypes/archetype-arena). The project's `README.md` already carries the archetype-by-archetype breakdown and the run/test instructions; this PRODUCT.md is the unified product view.

## 1. Summary

Four canonical multi-agent team topologies — **hierarchical** (boss-worker), **consensus** (voting), **round-robin** (dispatcher), **blackboard** (peer-to-peer swarm) — run over the *same* four-ticket support-triage batch, each wrapped in a fresh `MetricsCollector`, so §10.4's central claim ("no archetype dominates") becomes a metrics table you can read across instead of a slide you take on faith. Every archetype is built from one primitive, `make_agent(role, system_prompt, llm).ask(user, schema)` — a single LLM call, JSON-parsed and pydantic-validated at the boundary, with one typed-error-fed-back retry. Offline by default (`MockLlm`, a deterministic scripted queue, no API key); the same code path swaps to `OpenRouterLlm` (`openai` SDK against OpenRouter, a Gemini Flash model by default) when `OPENROUTER_API_KEY` is set. Zero new dependencies over the rest of the repo (`openai` + `pydantic` are already root deps).

## 2. PRD — see README.md

The archetype table, the shared workload rationale, and the run/test instructions live in [`../README.md`](../README.md). Summary:

- **Audience.** A reader of Chapter 10 comparing team topologies hands-on; the production target is any Python service picking a coordination pattern for an LLM-backed ticket triage workload.
- **Goals.** Run the same four support tickets through all four archetypes; make each archetype's coordination-vs-resolution cost visible in one metrics table; keep the whole thing offline-deterministic by default; stay a faithful, idiomatic-Python port of the TypeScript original.
- **Non-goals.** Multi-trial statistical averaging, a strictly-sequential workload, and an LLM-as-judge quality pass — all named as the extension path to the full §10.5 protocol, not built here.
- **Acceptance criteria.** (a) all four archetypes resolve all four tickets offline against `MockLlm`; (b) the metrics table reports wall ms / LLM calls / coordination calls / tokens / tickets resolved per archetype; (c) 26 offline tests pass without an API key via `MockLlm` + a fake `Clock`; (d) the same `run(llm, tickets, metrics)` call shape works unmodified against a live `OpenRouterLlm`.

## 3. SPEC — Functional & Non-Functional

**Functional**

- `src/agent.py` — `make_agent(role, system_prompt, llm)`: one LLM call, JSON parse + pydantic validation, retry-once with the typed error fed back.
- `src/llm.py` — the LLM seam: `Llm` protocol, `MockLlm` (ordered script queue), `OpenRouterLlm` (`openai` SDK against OpenRouter), `make_llm()` selection point.
- `src/archetypes/hierarchical.py` — supervisor classifies → delegates to specialist → drafts → supervisor QA.
- `src/archetypes/consensus.py` — three generalists propose independently (fanned out via `asyncio.gather`) → majority vote on category → moderator breaks a 3-way tie.
- `src/archetypes/round_robin.py` — LLM-free deterministic dispatch (`ticket i → worker i mod N`) → workers resolve concurrently via `asyncio.gather`.
- `src/archetypes/blackboard.py` — shared board; each round every specialist bids `{ticket_id, confidence}`; highest confident bid claims + resolves; `max_rounds` hard stop.
- `src/metrics.py` — `MetricsCollector`: wall ms (injected `Clock`), LLM calls, coordination calls, prompt/completion tokens, distinct tickets resolved.
- `src/tickets.py` — the shared four-ticket fixture (`T1`..`T4`) + the `TicketResolution` pydantic model every archetype must produce.
- `src/compare.py` — runs all four archetypes over the same batch, renders the metrics table + a closing note mapping rows back to §10.4.
- `src/main.py` — CLI entry: `compare` (default) or a single archetype with a readable step trace.

**Non-functional**

- Python (uv-managed); tests via `pytest`.
- Pydantic for the `TicketResolution` / classification / vote / bid models — the same "typed error fed back to the model on retry" behavior as the TS original's zod.
- Deterministic concurrency: `MockLlm.complete()` does no real I/O, so under `asyncio.gather` fan-out (consensus's 3 proposers, round-robin's 3 workers) the scripted responses are still consumed in a fixed, reproducible order.
- No framework (no LangGraph / Agents SDK / NeuronAI equivalent) — the four archetypes are plain control flow over one visible LLM call, matching the TS original's whole point.

**Out-of-scope**

- Multi-trial averaging, a strictly-sequential workload, and an LLM-as-judge quality pass (§10.5 extensions — see README "The metrics table" closing note).

## 4. User Stories

1. *As a Chapter 10 reader, I want to see all four team archetypes run over one identical workload so that "no archetype dominates" is something I can verify, not just read.*
   - Given the same four tickets (`T1`..`T4`), when `compare` runs, each archetype produces a full resolution set and its own row in the metrics table.

2. *As an engineer choosing a coordination pattern, I want the coordination-vs-resolution cost split visible so that I can see what "supervisor bottleneck" or "3x token cost" actually costs in calls and tokens.*
   - Given `MetricsCollector.record()` tags every call as coordination or resolution, when a run finishes, coordination calls and resolution calls (`llm_calls - coord_calls`) are both in the snapshot.

3. *As a test author, I want every archetype fully exercisable offline so that CI never depends on a live model or the wall clock.*
   - Given `MockLlm` is a deterministic ordered script and tests inject a fake `Clock`, when `pytest examples/ch10-team-archetypes/archetype-arena/tests` runs (default `-m "not live"`), all 26 offline agent/archetype/compare/metrics tests pass with zero network calls.

4. *As a developer extending this to a live run, I want the exact same code path to work against a real model so that "offline vs live" is a config flip, not a rewrite.*
   - Given `OPENROUTER_API_KEY` is set in `.env`, when `make_llm()` is called, it returns an `OpenRouterLlm` instead of a `MockLlm` and every archetype's `run()` call shape is unchanged.

## 5. Architecture

Identical topology to the TypeScript original (this is a faithful port) — see the shared diagrams:

**Context.**

![Context](context.png)

**Runtime — one compare run.**

![Runtime](runtime.png)

**Components.**

![Components](components.png)

## 6. Implementation Map

| Chapter primitive (§) | Implementation |
|------------------------|-----------------|
| The agent primitive (single call + parse + retry-once) | `src/agent.py` — `make_agent().ask()` |
| The LLM seam / offline-live swap | `src/llm.py` — `Llm`, `MockLlm`, `OpenRouterLlm`, `make_llm()` |
| Hierarchical / Boss-Worker (§10.1 row 1) | `src/archetypes/hierarchical.py` |
| Consensus / Voting (§10.1 row 2) | `src/archetypes/consensus.py` |
| Round-Robin / Dispatcher (§10.1 row 3) | `src/archetypes/round_robin.py` |
| Peer-to-Peer / Blackboard (§10.1 row 4) | `src/archetypes/blackboard.py` |
| Metrics capture (§10.5 "metrics to capture per trial") | `src/metrics.py` — `MetricsCollector` |
| The shared workload + output contract | `src/tickets.py` — `TICKETS`, `TicketResolution` |
| The §10.5 comparison protocol substrate | `src/compare.py` |
| CLI entry / trace | `src/main.py`, `src/trace.py` |
| Acceptance harness | `tests/test_{agent,archetypes,compare,metrics}.py`, `tests/live/test_smoke.py`, `tests/conftest.py` |

## 7. Summary

This project is the **Python runnable comparison substrate** for §10.4–§10.5 — a faithful port of the TypeScript original with the same four independent archetype modules sharing one agent primitive, one LLM seam, and one metrics contract, so the trade-offs Chapter 10 names in prose (supervisor bottleneck, 3x consensus cost, zero-coordination dispatch, bidding chatter) fall directly out of a table instead of being asserted. `asyncio.gather` stands in for the TS `Promise.all` fan-out; pydantic stands in for zod. It is deliberately a single-trial substrate: the README's closing note names the exact three extensions (N-trial averaging, a sequential workload, an LLM-as-judge pass) that turn it into the full §10.5 empirical protocol.

## 8. References

- Manuscript: Ch10 §10.1 (the four archetypes), §10.4 (no archetype dominates), §10.5 (empirical comparison protocol).
- Code: `src/{agent,compare,llm,main,metrics,tickets,trace}.py`; `src/archetypes/{hierarchical,consensus,round_robin,blackboard}.py`; `tests/`.
- External: `openai` (OpenRouter's OpenAI-compatible API), `pydantic`.
- Original: `agentic-ai-architectures/examples/ch10-team-archetypes/archetype-arena` (TypeScript).
- Sibling port: PHP replica at `agentic-ai-php/examples/ch10-team-archetypes/archetype-arena`.
