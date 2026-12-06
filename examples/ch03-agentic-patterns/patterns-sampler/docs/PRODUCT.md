# ch03 patterns-sampler (Python) — Product Design

> Companion document for **Chapter 3 §3.2–§3.4** of *Agentic AI Architectures*, Python port. The project's `README.md` already carries the pattern → file → scenario table and the run/test instructions; this PRODUCT.md is the unified product view.

## 1. Summary

A Python port of the TypeScript `patterns-sampler`: eight tiny, self-contained demos, one per agentic design pattern from Chapter 3 — Five-Step Loop, Reflection, Tool Use & ACI, Planning-as-DAG, Supervisor team, Evaluator-Optimizer, Dynamic Routing, and Handoff/Swarm. Each demo runs one fixed scenario end-to-end and prints a readable, numbered trace. The only shared abstraction is a one-method `Llm` protocol (`complete(req)`) with two implementations — a scripted, deterministic `MockLlm` for offline runs and tests, and `OpenRouterLlm` for live calls against the three OpenRouter alias tiers. Zero new dependencies: reuses the `openai` and `pydantic` packages already in the repo root `pyproject.toml`.

## 2. PRD — see README.md

The PRD lives in [`../README.md`](../README.md): the pattern → file → scenario table, use cases per pattern, offline/live run instructions, and the "Simplifications vs the TypeScript version" section. Summary:

- **Audience.** A reader of Chapter 3 wanting to see each pattern run in idiomatic Python, and a developer wanting a copy-pasteable pattern skeleton.
- **Goals.** One runnable, readable demo per pattern; identical demo code for offline (`MockLlm`) and live (`OpenRouterLlm`) execution; behavior parity with the TypeScript original, documented where it diverges.
- **Non-goals.** A framework or orchestration library; native tool-calling (structured output is JSON-in-text validated with `pydantic` instead); broad async adoption (only the Planning-DAG pattern is `async`, matching the convention of using async only where TS uses `Promise.all`).
- **Acceptance criteria.** (a) all 8 demos run to completion offline via `uv run python src/main.py`, no API key; (b) `make_llm()` transparently switches every demo to live models when `OPENROUTER_API_KEY` is set, with no demo-code changes; (c) offline tests (`pytest`) are fully deterministic, no network, no wall-clock assertions; (d) a bad model response never raises — it becomes a typed error string fed back to the model on retry.

## 3. SPEC — Functional & Non-Functional

**Functional**

- `src/llm.py` — the `Llm` protocol: `LlmRequest`/`LlmResponse` dataclasses, `OpenRouterLlm` (real, via the `openai` SDK against OpenRouter), `MockLlm` (ordered script queue), `make_llm(script)` (env-driven selection), and `parse_json()` (pydantic-validation JSON-in-text boundary).
- `src/trace.py` — the numbered, aligned trace printer plus an injectable clock so no pattern or test depends on wall-clock time.
- `src/patterns/p01_five_step_loop.py` … `p08_handoff_swarm.py` — eight pattern modules, each exposing a `run(llm, opts)` function and its own mock `SCRIPT`.
- `src/main.py` — CLI entry point: runs all 8 demos in order, or one by number (`uv run python src/main.py 06`).

**Non-functional**

- Python (per repo root `pyproject.toml`); tests via `pytest`, run with `uv run pytest`.
- Zero new dependencies — reuses the root `openai` and `pydantic` packages.
- Offline determinism is a hard requirement: `MockLlm` is a plain ordered queue (no randomness), token usage is estimated as `ceil(chars/4)` (no clock).

**Out-of-scope**

- Native tool-calling APIs, broad async/concurrency beyond the one pattern that needs it, and any orchestration framework.

## 4. User Stories

1. *As a reader of Chapter 3, I want to run each pattern in Python and see its trace so that the abstract pattern description becomes a concrete, inspectable control flow.*
   - Given `uv run python examples/ch03-agentic-patterns/patterns-sampler/src/main.py`, when the process runs, then all 8 demos execute in order and each prints a numbered, aligned trace ending in a one-line summary.

2. *As a developer evaluating Evaluator-Optimizer, I want to see the generator and evaluator disagree and converge so that I understand the oscillation guard and best-draft fallback.*
   - Given `src/main.py 06`, when the mock script runs scores 60 → 78 → 90, then the pattern accepts the round-3 draft once its score crosses `THRESHOLD = 85` and reports the round and score.

3. *As a developer with an OpenRouter key, I want the identical demo code to run against real models so that I can validate pattern behavior beyond the scripted mock.*
   - Given `OPENROUTER_API_KEY` is exported, when any demo runs, then `make_llm()` returns `OpenRouterLlm` instead of `MockLlm` with no changes to any pattern file.

4. *As a test author, I want offline tests to be deterministic so that CI never flakes on network or timing.*
   - Given `uv run pytest examples/ch03-agentic-patterns/patterns-sampler/tests -q`, when the suite runs, then every assertion is driven by `MockLlm`'s ordered script — no network call, no wall-clock read — in either `test_llm.py` or `test_patterns.py`; `tests/live/test_smoke.py` is marked `@pytest.mark.live` and excluded by default.

## 5. Architecture

Identical shape to the TypeScript original — same `Llm` seam, same eight patterns, same CLI-entry → pattern-module → seam layering; only file names and language idiom differ.

**Context.**

![Context](context.png)

**Runtime — representative pattern run (06 Evaluator-Optimizer).**

![Runtime](runtime.png)

**Components.**

![Components](components.png)

## 6. Implementation Map

| Chapter primitive (§) | Implementation |
|------------------------|-----------------|
| Five-Step Loop (§3.2.1) | `src/patterns/p01_five_step_loop.py` — scan-think-act-learn corridor-cleaning loop |
| Reflection (§3.3.1) | `src/patterns/p02_reflection.py` — generator + critic rubric loop, best-of-N fallback |
| Tool Use & ACI (§3.3.2) | `src/patterns/p03_tool_use.py` — invalid tool call → typed error → retry |
| Planning / plan-as-DAG (§3.3.3) | `src/patterns/p04_planning_dag.py` — `asyncio.gather` ready-set scheduling, storm-triggered replan |
| Multi-Agent supervisor (§3.3.4) | `src/patterns/p05_supervisor_team.py` — researcher → writer → editor delegation |
| Evaluator-Optimizer (§3.4.1) | `src/patterns/p06_evaluator_optimizer.py` — separate generator/evaluator tiers, threshold + oscillation guard |
| Dynamic Routing (§3.4.2) | `src/patterns/p07_dynamic_routing.py` — cheap classifier routes to small/mid/frontier tiers |
| Handoff / Swarm (§3.4.3) | `src/patterns/p08_handoff_swarm.py` — sales → tech → billing chain, ping-pong guard |
| The Llm seam (§3.1 design note) | `src/llm.py` — `Llm`, `OpenRouterLlm`, `MockLlm`, `make_llm()`, `parse_json()` |
| Trace + clock | `src/trace.py` |
| CLI entry point | `src/main.py` |
| Acceptance harness | `tests/test_llm.py` (seam), `tests/test_patterns.py` (per-pattern invariant), `tests/live/test_smoke.py` (opt-in live, `@pytest.mark.live`) |

## 7. Summary

This port carries the same eight-pattern, one-seam shape as the TypeScript original into idiomatic Python: `pydantic` replaces zod at the structured-output boundary, and only the Planning-DAG pattern uses `asyncio` (mirroring the TS `Promise.all` usage) — every other pattern is a plain synchronous function. The Handoff/Swarm pattern was implemented from the shared behavioral spec and diverges from the TypeScript version in three documented, deliberate ways (turn count, guard mechanism, hop cap) — see the README's "Simplifications" section for the full list.

## 8. References

- Manuscript: Ch3 §3.2 (Five-Step Loop), §3.3 (Reflection, Tool Use & ACI, Planning, Multi-Agent), §3.4 (Evaluator-Optimizer, Dynamic Routing, Handoff/Swarm).
- Code: `src/{llm,trace,main}.py`; `src/patterns/p{01..08}_*.py`; `tests/`.
- External: `openai` SDK, `pydantic`, OpenRouter gateway (`~google/gemini-flash-latest, ~anthropic/claude-haiku-latest, ~google/gemini-pro-latest`).
- Cross-chapter: Ch11 (A2A is the cross-org version of Handoff/Swarm), Ch12 (MCP standardises the ACI boundary Tool Use previews); the TypeScript original at `agentic-ai-architectures/examples/ch03-agentic-patterns/patterns-sampler` is the reference implementation this port mirrors.
