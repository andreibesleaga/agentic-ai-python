# Validation Reasoning Loop (Python) — Product Design

> Companion document for **Chapter 7 §7.11** of *Agentic AI Architectures: Multi-Agent System
> Patterns with TypeScript* (Besleaga, First Edition), Python port. Same product-design map as the TypeScript
> original's `docs/PRODUCT.md`, restated for the Python stack.

## 1. Summary

A propose-validate-score-execute-reflect loop that gates every model proposal through a System-2
typed validator + meta-cognitive scorer before any tool fires, and writes failure trajectories into
the Ch6 Experience Buffer. Implements the §7.6.2 *Soft Symbolic Control* pattern with the §7.8
four-step deliberation cycle, plus the §6.4.2 reflection-augmented persistence — about 120 lines of
code in `loop.py` plus a scripted/LLM proposer, a mock toolset, and a vendored copy of the Ch6
buffer. Zero new dependencies: `pydantic` (schemas) and `httpx` (the OpenRouter call) are already
repo root dependencies.

## 2. PRD — Product Requirements

- **Audience.** An agent author who wants more than ReAct: explicit validation of the plan before
  execution, with failure capture for future replay.
- **Problem.** A bare loop (Ch4) can execute partially-valid plans that satisfy the model's intent
  but violate domain constraints (missing evidence, duplicate calls, mutual-exclusion violations).
  Loss of failure data means the next run repeats the same mistake.
- **Goals.** (a) typed plan + step schemas; (b) constraint validator with concrete rejection reasons;
  (c) meta-cognitive scorer for required-tool coverage; (d) per-step error capture into the Ch6
  buffer; (e) bounded re-proposal under a `max_iter` ceiling.
- **Non-goals.** Parallel tree search (deferred to Ch9), distributed validation (Ch15), compliance
  gates (Ch15 proxy).
- **Acceptance criteria.** (a) no tool fires until a plan clears the validator; (b) on rejection the
  loop re-proposes within `max_iter`; (c) every executed step has ≥1 evidence citation; (d)
  rejections and iteration-ceiling failures persist as reflections in the Ch6 buffer.

## 3. SPEC — Functional & Non-Functional

**Functional**

- `run_reasoning_loop(goal, ctx)` runs the propose → validate → score → execute → reflect cycle
  (async).
- `Plan` / `Step` pydantic models; `Plan` requires ≥1 step, `Step` requires ≥1 evidence citation.
- `validate(plan, recent)` returns `None` (pass) or `Rejection(reason, offending_step_id=None)`.
- `score(plan, required)` returns 0..1 coverage of required tools; the default gate is 0.66.
- `ctx.propose(goal, prior)` is a callback the host supplies — scripted offline, LLM-driven when
  `OPENROUTER_API_KEY` is set.
- `src/llm.py` is the single LLM touchpoint: `complete_json()` returns the raw model text, or `None`
  whenever the caller must fall back (no key, non-2xx, timeout, transport error).
- Failures and ceiling-exhaustion both write `Experience` records via `ctx.buffer.add(...)`.

**Non-functional**

- Fully type-hinted, `ruff` (E,F,I,UP) clean, Python 3.11+ floor and clean on 3.12/3.13/3.14.
- The whole offline suite is keyless, network-free and deterministic: the scripted proposer is a
  fixed 3-plan cycle, every buffer takes a seeded RNG, and `LoopContext.now` is a fixed clock in
  tests.
- Vendored **byte-identical** copy of the Ch6 buffer at `src/buffer.py` — a deliberate copy, no
  cross-example import and no workspace dependency.

**Out-of-scope**

- Parallel branch exploration; cross-process synchronisation; non-buffer persistence.

## 4. User Stories

1. *As an agent author, I want plan validation before any tool fires so that bad plans never produce
   side-effects.*
   - Given a plan with a step missing evidence, when the schema gate and `validate()` run, the plan
     is rejected (`schema-invalid` / `missing-evidence` with the offending step id) and no tool is
     dispatched.

2. *As an agent author, I want a numeric quality score so that "succeeded by skipping required steps"
   is rejected.*
   - Given a plan that skips the required `validate-evidence` tool, when `score(plan, required)`
     runs, the result is 0.5 < 0.66 and the loop re-proposes.

3. *As an agent author, I want failure reflections persisted so that the next run learns from this
   one.*
   - Given a step raises during execution, when the `except` handler runs, a failure `Experience`
     with the verbalized error reflection appears in `buffer.json` via `ctx.buffer.add()`.

4. *As an agent author, I want a bounded re-propose ceiling so that an unsolvable goal doesn't burn
   unbounded tokens.*
   - Given `max_iter = N` consecutive rejections, when the ceiling is reached, the loop writes a
     `loop-exhausted:` reflection and returns `LoopResult(ok=False, error=prior)`.

5. *As a CI operator, I want the example green with no keys and no network.*
   - Given no `OPENROUTER_API_KEY`, when the suite runs, the scripted proposer drives every test and
     `llm.complete_json()` returns `None` without attempting a request.

## 5. Architecture

**Context.** One process. The loop talks to three collaborators: a proposer (scripted, or OpenRouter
over httpx), a mock toolset, and the vendored Ch6 Experience Buffer backed by one local JSON file.

**Runtime — propose / validate / score / execute / reflect.**

```
goal ──▶ propose(goal, prior) ──▶ candidate (dict)
                                    │
                        4a schema gate: Plan.model_validate  ──fail──▶ prior = schema-invalid ──┐
                                    │                                                            │
                        4b validate(plan, recent)            ──fail──▶ prior = <rule reason> ────┤ re-propose
                                    │                                                            │ (max_iter)
                        4c score(plan, required) >= 0.66     ──fail──▶ prior = score-too-low ────┘
                                    │
                        4d for step in plan.steps: await dispatch(step)
                                    │                 └──raise──▶ 4e buffer.add(failure + reflection) ──▶ ok=False
                                    ▼
                              ok=True, results

  ceiling exhausted ──▶ 4f buffer.add(loop-exhausted + reflection) ──▶ ok=False
```

**Components.** `loop.py` (`Step`, `Plan`, `Rejection`, `validate`, `score`, `LoopContext`,
`LoopResult`, `run_reasoning_loop`) · `propose.py` (3 scripted plans + prompt + fallback) ·
`llm.py` (the OpenRouter seam) · `tools.py` (5 mock tools incl. the `boom` failure path) ·
`buffer.py` (vendored Ch6) · `main.py` (CLI demo).

## 6. Implementation Map

| Chapter primitive (§) | Implementation |
|------------------------|-----------------|
| System-1 hypothesis (§7.4) | `ctx.propose(goal, prior)` — `propose.py` |
| System-2 constraint validator (§7.6.2) | `validate(plan, recent)` in `loop.py` |
| Meta-cognitive scoring (§7.8 step 4) | `score(plan, required)` |
| Async tool execution boundary | per-step `try/except` in `run_reasoning_loop` |
| Reflection-augmented buffer write (§6.4.2) | `ctx.buffer.add({"outcome": "failure", "reflection": ...})` |
| Bounded re-propose | `max_iter` + the scripted three-plan cycle in `propose.py` |
| Offline-fallback LLM seam (repo convention) | `llm.complete_json()` returning `None` on every failure mode |

## 7. Summary

This project is the Ch4 ReAct loop reinforced with two new gates: a typed constraint validator and a
meta-cognitive scorer. Failure becomes data, not noise, by feeding the Ch6 buffer. Ch9's
`kaiban-distributed` runs this same shape across an actor mesh; Ch14's `observable-agent` instruments
it with OTel + a verifier; Ch15's `compliance-proxy` wraps it in an external governance layer. The
chapter's explicit point: the loop's pattern is the composition of §4.4 + §4.5 + §6.4.

## 8. References

- Manuscript: Ch7 §7.4 (Reflection family), §7.6.2 (Soft Symbolic Control), §7.8 (4-step gate),
  §7.11 (this hands-on).
- Code: `src/loop.py`, `src/propose.py`, `src/llm.py`, `src/tools.py`, `src/main.py`,
  `src/buffer.py` (vendored); `tests/test_loop.py` (6 acceptance tests), `tests/test_propose.py`
  (4 proposer-fallback tests), `tests/test_llm.py` (4 seam tests), `tests/live/test_smoke.py` (2,
  deselected by default).
- TypeScript original:
  `agentic-ai-architectures/examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/`.
- Cross-chapter: Ch4 §4.8 (base loop), Ch6 §6.4 (buffer), Ch9 (distributed), Ch14 (instrumentation),
  Ch15 (proxy).
