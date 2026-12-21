# Agentic Data Stack (Python) — Product Design

> Companion document for **Chapter 5** of *Agentic AI Architectures: Multi-Agent System Patterns
> with TypeScript* (Besleaga, First Edition), Python port. The project's
> [`../README.md`](../README.md) carries the pattern table, the run/test instructions and the
> "Simplifications vs the TypeScript version" section; this document is the unified product view.

## 1. Summary

A single Python pipeline demonstrating three foundational data-stack patterns from Chapter 5 —
**Structured Ingestion** (§5.2), the **Dual-Validator Boundary** (§5.3), and the **Hybrid Memory
Vault** with alpha/beta/gamma scoring (§5.4). No Docker, no databases, and — unlike the TypeScript
original — no API key either: the whole demo runs offline against canned research briefs and a
deterministic seeded pseudo-embedding, and switches to `gpt-4o-mini` + `text-embedding-3-small` the
moment `OPENAI_API_KEY` is set. The chapter's larger illustrative listings (live Databricks, live
Kafka, live A2A executor) remain explicitly deferred; this project is the deterministic in-memory
port. Zero new dependencies: `openai` and `pydantic` are already root dependencies.

## 2. PRD — Product Requirements

- **Audience.** Anyone building an agent that ingests heterogeneous documents and queries a memory
  store; the patterns here precede every later chapter's data layer.
- **Problem.** Real ingestion sources (PDFs, web, tabular) expose mismatched shapes; a
  probabilistic-deterministic boundary needs explicit validation; recency, importance and
  similarity are competing signals during retrieval.
- **Goals.** (a) one normalised result type across ingestion backends; (b) two validators in
  concert, each sized to its boundary — pydantic where a schema must also *constrain* the model, a
  hand-rolled check where per-event cost dominates; (c) hybrid retrieval mixing cosine similarity
  with recency decay and importance weighting; (d) ship with no external services **and no API
  key**.
- **Non-goals.** Production pgvector / Snowflake / Databricks (deferred to live-services
  chapters); cross-process synchronisation; a semantic offline embedding.
- **Acceptance criteria.** (a) `NormalizedIngestionResult` shape stable across backends;
  (b) pydantic parse errors surface at the agent boundary as a message the model can act on, and
  the telemetry lane routes malformed events to a DLQ instead of raising into the pipeline;
  (c) `alpha·cosine + beta·recency + gamma·importance` retrieval returns the expected ordering
  against fixtures; (d) the offline suite is green with no key, no network and no wall-clock read.

## 3. SPEC — Functional & Non-Functional

**Functional**

- `ingest_topic(topic, clock=)` — the topmost entry, returning `NormalizedIngestionResult`.
- `validation/schemas.py` — `ResearchBrief` (pydantic, strict, frozen) for LLM input/output;
  `check_telemetry_event` / `ingest_telemetry_event` (hand-rolled) for the tight telemetry loop;
  `AgentTelemetryEventSchema` as the pydantic mirror that keeps the cheap lane honest.
- `HybridMemoryVault` — in-memory port storing `MemoryEntry{id, content, embedding, importance,
  created_at}`, scoring with weighted alpha/beta/gamma and returning `RetrievedMemory{entry,
  hybrid_score, cosine_similarity, recency_decay}`.
- `llm.py` — the single LLM seam: `embed_text`, `generate_object`, `pseudo_embedding`,
  `openai_json_schema`, and the env reads (`has_api_key`, `chat_model`, `embedding_model`).
- `research_topic(topic, clock=)` — the composed pipeline; `main.py` — the two-phase demo runner.

**Non-functional**

- Python ≥ 3.11, clean on 3.12/3.13/3.14; `ruff` clean under `E,F,I,UP,B,SIM,RET,C901`.
- Zero new dependencies — reuses the root `openai` and `pydantic` packages.
- Determinism is a hard requirement: no `random`, no `time.time()` outside the single
  `clock.real_clock` default, no wall-clock assertion anywhere in the suite.
- Pure core / effects at the edges: the vault and the validators are pure functions of their
  inputs; every network call and env read is confined to `llm.py`.

**Out-of-scope**

- Persistent vector store, real-time ingestion, cross-agent memory sharing, semantic offline
  embeddings.

## 4. User Stories

1. *As an agent author, I want one ingestion-result shape so that my downstream nodes don't branch
   on source type.*
   - Given different inputs, when `ingest_topic` runs, the result conforms to
     `NormalizedIngestionResult` regardless of source. (`test_research_agent.py`)

2. *As an agent author, I want LLM outputs validated before any tool sees them so that hallucinated
   shapes don't reach my code.*
   - Given a malformed LLM response, when pydantic parses it, `validate_research_brief` raises
     `LLM output validation failed: <field>: <reason>` — formatted for the model to self-correct on
     the next turn. (`test_validation.py`)

3. *As an agent author, I want high-frequency telemetry validated cheaply so that I don't pay
   full-schema overhead for every span.*
   - Given thousands of telemetry events, when `check_telemetry_event` validates them, the happy
     path allocates nothing and raises nothing; and the cheap lane provably accepts and rejects the
     same events as the pydantic mirror. (`test_validation.py` parity block, 14 fixtures)

4. *As an agent author, I want recency-aware retrieval so that stale memories don't outrank fresh
   ones at the same similarity.*
   - Given two records with identical cosine but different timestamps, when `retrieve` runs, the
     recent record ranks higher by exactly `beta · (1 - exp(-0.00005 · age_seconds))`.
     (`test_memory.py`)

5. *As a reader without an API key, I want the whole chapter's pipeline to run anyway so that the
   patterns are inspectable before I spend a cent.*
   - Given no `OPENAI_API_KEY`, when `src/main.py` runs, both phases complete and exit 0; and given
     a key that the provider rejects, the same deterministic output is produced rather than a
     crash. (`test_llm.py`)

## 5. Architecture

Same shape as the TypeScript original — same three patterns, same ingest → validate → store →
retrieve runtime, same module split (`memory/`, `validation/`, `agent/`); only file names, language
idiom and the two substituted libraries differ. Two structural additions, both in service of the
determinism bar: an injectable `Clock` (`src/clock.py`) threaded through everything that reads a
timestamp, and the offline lane inside the `llm.py` seam.

Layering, outermost first:

- **Edge** — `main.py`: printing, the two demo phases, `.env` loading.
- **Composition** — `agent/research_agent.py`: the four-step pipeline, no I/O of its own.
- **Adapter** — `llm.py`: the *only* module that reads env vars or calls OpenAI, with the
  three-branch fallback (no key / key / key-but-failed) behind one function per touchpoint.
- **Pure core** — `memory/hybrid_vault.py`, `validation/schemas.py`, `ingestion_types.py`,
  `clock.py`: no I/O, no globals, no wall clock.

The architecture diagrams (context / runtime / components) live with the TypeScript original at
`agentic-ai-architectures/examples/ch05-agentic-data/memory-data/docs/` and apply unchanged.

## 6. Implementation Map

| Chapter primitive (§) | Implementation |
|------------------------|-----------------|
| Structured Ingestion (§5.2) | `src/ingestion_types.py` + `ingest_topic` in `src/agent/research_agent.py` |
| Dual-Validator Boundary (§5.3) | `src/validation/schemas.py` — pydantic lane + hand-rolled lane, side by side |
| Structured generation (§5.3) | `llm.generate_object` — pydantic model → strict OpenAI JSON Schema |
| Hybrid Memory Vault (§5.4) | `src/memory/hybrid_vault.py` with alpha/beta/gamma scoring |
| Embeddings for the vault (§5.4) | `llm.embed_text` (live) / `llm.pseudo_embedding` (offline, deterministic) |
| Injectable time | `src/clock.py` — `real_clock` (Unix ms) and `FixedClock` |
| Acceptance harness | `tests/test_{memory,validation,llm,research_agent}.py`; `tests/live/test_smoke.py` (`@pytest.mark.live`) |
| Illustrative listings explicitly deferred | Databricks (§5.6), Kafka (§5.7), A2A (§5.8) — *not* in this repo |

## 7. Summary

This is the smallest honest illustration of the chapter's three patterns, carried into Python with
one deliberate upgrade over the TypeScript original: it runs, and its full test suite passes, with
no API key at all. That is bought with a pure, seeded pseudo-embedding rather than a mocked client,
which means the offline suite asserts on real cosine numbers instead of on stubs. The scoring
constants and the `RetrievedMemory` shape are ported verbatim because the manuscript prints them,
and a test asserts them so drift fails CI. Every later chapter's data layer leans on one of these
three: Ch6 reuses the persisted-store contract; Ch7 reuses the validation boundary; Ch9 distributes
the memory vault across actors; Ch14 instruments the validators and the vault for cost and accuracy
metrics.

## 8. References

- Manuscript: Ch5 §5.2 (ingestion), §5.3 (dual-validator), §5.4 (hybrid vault), §5.6 (MindsDB
  federated lane).
- Code: `src/{main,clock,llm,ingestion_types}.py`, `src/{agent,memory,validation}/`, `tests/`.
- External: `openai` SDK (chat completions with JSON-schema `response_format`, embeddings),
  `pydantic` v2.
- TypeScript original: `agentic-ai-architectures/examples/ch05-agentic-data/memory-data`
  (Vercel AI SDK `ai` + `@ai-sdk/openai`, zod, valibot) — the reference this port mirrors.
- Cross-chapter: Ch6 (buffer), Ch7 (validator wrapper), Ch9 (distributed memory), Ch14
  (observability of validators).
