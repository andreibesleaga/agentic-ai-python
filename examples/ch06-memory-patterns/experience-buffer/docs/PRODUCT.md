# Experience Buffer (Python) — Product Design

> Companion document for **Chapter 6 §6.7** of *Agentic AI Architectures: Multi-Agent System Patterns
> with TypeScript* (Besleaga, First Edition), Python port. Same product-design map as the TypeScript
> original's `docs/PRODUCT.md`, restated for the Python stack.

## 1. Summary

A single file-backed Python module that lets an agent **learn from its own past** by writing
reflection-augmented experience records into a prioritized buffer and replaying high-priority entries
on subsequent turns. The buffer combines a pydantic-validated record type, a SumTree for O(log N)
priority-weighted sampling, and a JSON file as the durability surface. It materialises §6.4
Prioritized Experience Replay + §6.4.2 Reflection-Augmented Buffer + §4.6 State Checkpointing at
buffer granularity, in roughly 160 lines of code and zero new dependencies (`pydantic` is already a
repo root dependency).

## 2. PRD — Product Requirements

- **Audience.** A single autonomous loop (e.g. the Chapter 4 ReAct loop, or Chapter 7's
  `validation-reasoning-loop`) running locally on Python ≥ 3.11; one user goal at a time.
- **Problem.** Uniform replay under-samples critical events; naive priority queues stall a
  high-frequency action loop; failures are usually discarded rather than mined.
- **Goals.** (a) record every action with state/reward/reflection; (b) sample with priority bias in
  O(log N); (c) survive process restarts; (d) bounded memory via lowest-priority eviction.
- **Non-goals.** Distributed storage; multi-agent coordination; vector search (deferred to Ch9 and
  Ch5 respectively).
- **Acceptance criteria (Table 6-4 in the manuscript).** (a) `add` / `sample` / `update_priority`
  each O(log N); (b) high-reward and high-error events sampled more often than uniform; (c)
  reflections persist across restarts; (d) at-capacity eviction preserves the top-*k* priority
  entries.

## 3. SPEC — Functional & Non-Functional

**Functional**

- `add(e: Experience | dict)`: pydantic-validate, write to a free or evicted slot, update the
  SumTree, persist.
- `sample(k: int)`: return up to *k* priority-weighted experiences using SumTree segment sampling,
  drawing from the injectable `rng`.
- `update_priority(id, priority)`: re-weight a stored experience (e.g. after a TD-error update).
- `size()` / `list()` / `_load()` / `_persist()`: convenience + the persist/load contract.
- `Experience` model: `id, state, action, reward, outcome, reflection?, priority, ts`.

**Non-functional**

- Fully type-hinted, `ruff` (E,F,I,UP) clean, Python 3.11+ floor and clean on 3.12/3.13/3.14.
- Persistence is a synchronous whole-file rewrite after every mutation — simple and durable, not
  high-throughput.
- Single-writer model; no locking. Concurrent processes corrupt the buffer.
- Empty-tree sampling returns `[]` (no exceptions).
- **Determinism:** the buffer never reads the clock (`ts` is supplied by the caller) and never calls
  bare `random.*` — the sampling RNG is a constructor argument. Every test seeds it, so the
  priority-ratio assertion is exact rather than statistical.

**Out-of-scope**

- Concurrent writers, vector search, networked replication.

## 4. User Stories

1. *As an agent loop, I want to write a `failure` event with a verbalized reflection so that the next
   planning step can retrieve it before re-trying.*
   - Given an `Experience` with `outcome="failure"` and a `reflection` string, when `add()` is
     called, the entry is persisted to `buffer.json` with priority unchanged.
   - When `sample(k)` runs in a fresh process, the failure entry is reachable.

2. *As an agent loop, I want priority-weighted sampling so that high-error events are surfaced more
   often than uniform.*
   - Given 10 entries — 5 with priority 0.1, 5 with priority 1.0 — when `sample(3) × 5000` runs, the
     priority-1.0 entries are selected ~10× more often than the 0.1 ones (matches the ratio of
     priorities).

3. *As an agent loop, I want capacity-bounded storage so that a long-running session doesn't grow
   memory without bound.*
   - Given a buffer at capacity, when `add()` is called, the lowest-priority entry is evicted; the
     top-*k* entries by priority are preserved.

4. *As an agent loop, I want to resume after a crash so that I keep the priority structure I've
   earned.*
   - Given a populated `buffer.json` on disk, when a new `ExperienceBuffer` is constructed with the
     same path, the SumTree is rebuilt and `size()` matches the on-disk record count.

## 5. Architecture

**Context.** One process. The agent loop calls `add()` / `sample()` / `update_priority()`; the buffer
owns exactly one JSON file on local disk. No network, no service, no other collaborator.

**Runtime — one write + one sample cycle.**

```
agent loop ──add(record)──▶ Experience.model_validate  ──▶ slot = free | lowest-priority
                                                        ──▶ SumTree.update(slot, priority)
                                                        ──▶ write buffer.json (whole file)

agent loop ──sample(k)───▶ total = SumTree.total()      ──▶ k stratified targets from rng
                                                        ──▶ SumTree.sample(target) → slot  (O(log N))
                                                        ──▶ [Experience, ...]
```

**Components.** `Experience` (pydantic record) · `SumTree` (flat array of `2*capacity-1` node sums) ·
`ExperienceBuffer` (slot table + tree + JSON file) · `src/main.py` (CLI demo).

## 6. Implementation Map

| Chapter primitive (§) | Implementation in this repo |
|------------------------|------------------------------|
| Episodic memory (§6.3.1) | `class Experience` + JSON file of typed entries |
| Prioritized Experience Replay (§6.4.1) | `class SumTree` in `src/buffer.py` |
| Reflection-Augmented Buffer (§6.4.2) | Optional `reflection: str \| None` field on `Experience` |
| State Checkpointing (§4.6) | `_persist()` after every mutation; `_load()` on construction |
| Acceptance test (a) O(log N) | `tests/test_buffer.py` — 1024 adds + 8192 samples assertion |
| Acceptance test (b) priority weighting | `tests/test_buffer.py` — 10× ratio assertion, seeded RNG |
| Acceptance test (c) restart persistence | `tests/test_buffer.py` — reflection round-trip through a new instance |
| Acceptance test (d) top-*k* retention | `tests/test_buffer.py` — eviction assertion |

## 7. Summary

The Experience Buffer is the simplest module in the book that demonstrates four memory primitives at
once: episodic capture, prioritized replay, reflection augmentation, and durable persistence. It
deliberately omits vector search (Ch5), multi-agent distribution (Ch9), and full Reflexion-style
learning loops (Ch7) — those layers compose on top of this contract. The §4.6 Checkpointer interface
reappears here at buffer granularity, and Ch7's `validation-reasoning-loop` vendors a byte-identical
copy of this module to persist failure reflections back into the reasoning cycle.

## 8. References

- Manuscript: Ch6 §6.4 (Prioritized Experience Replay), §6.4.2 (Reflection-Augmented Buffer), §6.7
  (hands-on), Table 6-4 (PRD), Figure 6-3 (module diagram).
- Code: `src/buffer.py` (~160 lines), `tests/test_buffer.py` (5 acceptance tests), `src/main.py`
  (CLI demo).
- TypeScript original: `agentic-ai-architectures/examples/ch06-memory-patterns/experience-buffer/`.
- Cross-chapter: Ch4 §4.6 (Checkpointer), Ch7 §7.11 (consumer), Ch14 (observability of the buffer).
