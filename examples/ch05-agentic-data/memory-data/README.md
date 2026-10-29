# ch05 memory-data (Python)

Chapter 5 — [`The Agentic Data Stack`](../) · Python port of the TypeScript original at
[`agentic-ai-architectures/examples/ch05-agentic-data/memory-data`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch05-agentic-data/memory-data).

The three foundational patterns of Chapter 5's agentic data stack, wired into one end-to-end
pipeline: ingest a topic, generate a schema-validated research brief, emit validated telemetry,
embed the result, store it in a hybrid memory vault, then retrieve against it with alpha/beta/gamma
scoring. No Docker, no database, no API key required — the whole demo runs offline against canned
briefs and a deterministic seeded pseudo-embedding. Set `OPENAI_API_KEY` and the identical code
path calls `gpt-4o-mini` and `text-embedding-3-small` for real. Zero new dependencies: `openai`
and `pydantic` are already in the repo root `pyproject.toml`.

## What it demonstrates

| Pattern | § | What it shows |
| ------- | - | ------------- |
| **Structured Ingestion** | 5.2 | `NormalizedIngestionResult` — one shape for every ingestion backend |
| **Dual-Validator Boundary** | 5.3 | pydantic at the LLM edge + a hand-rolled validator on the telemetry firehose |
| **Hybrid Memory Vault** | 5.4 | alpha/beta/gamma scoring: cosine similarity + recency decay + importance weight |

The vault is the chapter's pgvector SQL query rewritten as pure Python, with the constants carried
over unchanged:

```
score = 0.70 · cosine_similarity
      + 0.20 · exp(-0.00005 · age_seconds)     ← recency decay
      + 0.10 · (importance / 10)               ← explicit weight
```

The three weights are intentionally exposed — a compliance agent leans on `importance`; a chat
assistant leans on `recency`. Tuning belongs with the architect, not buried in the DB layer.

## Module layout

```
src/
├── main.py                     # demo runner: Phase 1 research/validate/store, Phase 2 retrieve
├── clock.py                    # the injectable Clock: real_clock (Unix ms) + FixedClock for tests
├── llm.py                      # the seam: OpenAI structured output + embeddings, offline fallbacks
├── ingestion_types.py          # NormalizedIngestionResult (§5.2)  [TS: src/types.ts]
├── validation/schemas.py       # ResearchBrief (pydantic) + telemetry validator, both lanes (§5.3)
├── memory/hybrid_vault.py      # HybridMemoryVault, alpha/beta/gamma scoring (§5.4)
└── agent/research_agent.py     # ingest → generate → embed → telemetry pipeline
tests/
├── conftest.py                 # puts src/ on sys.path for import-without-install
├── test_memory.py              # port of memory.test.ts + the decay cases `now` injection unlocks
├── test_validation.py          # port of validation.test.ts + the two-lane parity block
├── test_llm.py                 # the seam: pseudo-embedding purity, the three-branch fallback
├── test_research_agent.py      # the pipeline end to end under a frozen clock
└── live/test_smoke.py          # @pytest.mark.live — real OpenAI calls, excluded by default
```

## Prerequisites

- **Python** ≥ 3.11 and **uv** (repo root `pyproject.toml` supplies `openai` + `pydantic`).
- An **OpenAI** API key — https://platform.openai.com/api-keys — only needed to run live; offline
  is the default and needs nothing.

## Run offline

No environment variables needed — this is the default.

```bash
uv run python examples/ch05-agentic-data/memory-data/src/main.py
```

Exits `0` and prints both phases. Offline, structured generation returns a canned brief per demo
topic and embeddings come from the seeded pseudo-embedding, so the output is byte-identical on
every run and on every machine.

## Run live (env vars)

```bash
cp examples/ch05-agentic-data/memory-data/.env.example examples/ch05-agentic-data/memory-data/.env
$EDITOR examples/ch05-agentic-data/memory-data/.env    # set OPENAI_API_KEY=sk-...
uv run python examples/ch05-agentic-data/memory-data/src/main.py
```

| Variable | Purpose | Offline default |
| -------- | ------- | --------------- |
| `OPENAI_API_KEY` | structured generation + embeddings | unset → canned briefs + seeded pseudo-embedding |
| `OPENAI_MODEL` | chat model for structured output | `gpt-4o-mini` (same id as the TS original) |
| `OPENAI_EMBEDDING_MODEL` | embedding model | `text-embedding-3-small` (1536-dim, same as TS) |

A key that is set but *rejected* falls back to the exact same deterministic output rather than
crashing — and the demo prints `Lane : offline fallback`, so the substitution is never silent.

## Test

```bash
# offline, deterministic, no key needed (this is what CI runs)
uv run pytest examples/ch05-agentic-data/memory-data/tests -q

# live smoke tests (real OpenAI calls) - requires OPENAI_API_KEY
OPENAI_API_KEY=sk-... uv run pytest -m live \
    examples/ch05-agentic-data/memory-data/tests/live -q
```

78 offline tests, 4 live. Every test that touches age injects a fixed past instant
(`T0 = 1_700_000_000_000.0`, i.e. 2023-11-14T22:13:20Z) — no assertion in this project reads the
wall clock, and no offline test touches the network.

## Design notes

**The clock is injectable everywhere age matters.** `HybridMemoryVault(clock=...)` plus per-call
`store(..., now=)` / `retrieve(..., now=)`. That is the one structural addition to the vault, and
it is what makes the recency term testable: `test_memory.py` asserts
`recency_decay == exp(-0.00005 · 3600) == 0.8352702114` for an hour-old memory, and asserts the
full hybrid score against the chapter's formula. The scoring math itself stays pure — no clock, no
I/O, no globals. Effects live only in the thin `llm.py` adapter (the sole place that reads env
vars or talks to OpenAI) and in `main.py`.

**The offline embedding is a pure function of its text.** `pseudo_embedding` hashes each word and
each character trigram into one of 1536 buckets, signs each by a further bit of the same digest,
and L2-normalises. So `cosine_similarity(v, v) == 1.0` exactly, identical text always yields an
identical vector, and texts sharing vocabulary genuinely score higher — which is why the offline
Phase 2 ranks the vector-database brief first for the query *"hybrid memory scoring with recency
decay"* rather than returning noise. It is lexical, not semantic: "car" and "automobile" are near
orthogonal here where a real embedding would put them together. That is the honest limit of
running this example without a key.

## Simplifications vs the TypeScript version

- **Two validators, a different two.** The original runs zod (LLM boundary) and valibot
  (telemetry). This port runs **pydantic** (LLM boundary) and a **hand-rolled validator**
  (telemetry). Valibot's pitch is "<1 KB, cheap enough for thousands of events per second"; in
  Python the honest analogue is no validation library at all — ~20 lines of `isinstance` checks
  driven by a lookup table, no model construction and no exception on the happy path. The duality
  is the chapter's teaching point, so **both lanes are kept and proven to agree**: a pydantic
  mirror (`AgentTelemetryEventSchema`, in strict mode) sits beside the hand-rolled one, and
  `test_validation.py` parametrises 14 good/bad fixtures asserting the two accept and reject
  exactly the same events. Net library count still drops by one, which is the documented
  reduction.
- **`generateObject` → OpenAI JSON-schema `response_format`.** No Vercel AI SDK; `llm.py` calls
  the official `openai` SDK directly, compiling the pydantic model to the strict JSON Schema
  OpenAI's structured-output mode wants. Strict mode rejects some JSON-Schema keywords
  (`minLength`, `maximum`, `default`, …), so those are stripped from the *wire* schema while
  pydantic still enforces every one of them on the response — the constraint is dropped as a hint
  to the model, never as a check.
- **`embed` → OpenAI embeddings + an offline stand-in.** Same model, same 1536 dimensions. The
  TypeScript original has no offline mode at all and requires a key to run; this port adds the
  deterministic fallback described above, which is why its test suite can assert on real
  similarity numbers.
- **Offline briefs are canned, not generated.** Three real, topic-specific briefs (the ch05
  equivalent of ch03's scripted `MockLlm` replies) plus a template for any other topic. They
  demonstrate *pipeline mechanics*, not model quality — the same honesty note the rest of this
  repo's ports carry.
- **Field names are snake_case.** `RetrievedMemory` keeps the same four fields in the same order —
  `entry`, `hybrid_score`, `cosine_similarity`, `recency_decay` (TS: `hybridScore`,
  `cosineSimilarity`, `recencyDecay`) — and the same holds for `NormalizedIngestionResult`,
  `ResearchBrief` and the telemetry event. The constants (`0.00005`, `0.70`, `0.20`, `0.10`) and
  the field *set* are ported verbatim; only the casing is Python's. `test_memory.py` asserts both,
  so drift fails CI.
- **`src/types.ts` → `src/ingestion_types.py`.** `src/` is on `sys.path`, and a module named
  `types` would shadow the standard library's. Same contents.
- **No randomness anywhere.** The original uses `randomUUID()` for telemetry event ids and
  `Math.random()` for simulated CPU/memory metrics. This port derives event ids from
  `uuid.uuid5(namespace, "workflow:agent:sequence")` — still well-formed UUIDs, but reproducible —
  and derives the simulated metrics from the event's sequence number.
- **Synchronous.** The TypeScript pipeline is `async` throughout; nothing here runs concurrently,
  so every function is a plain sync call — the convention used across this port (async only where
  the TypeScript uses `Promise.all`).
- **No screenshot or diagram assets.** `docs/PRODUCT.md` carries the product view in prose; the
  architecture diagrams live with the TypeScript original.

## Cross-chapter ties

| Chapter | Connection |
| ------- | ---------- |
| Ch 6 `experience-buffer` | Reuses the persisted-store contract this vault establishes. |
| Ch 7 `validation-reasoning-loop` | Reuses the §5.3 validation boundary as a reasoning gate. |
| Ch 9 `kaiban-distributed` (TypeScript) | Distributes the memory vault across actors. |
| Ch 14 `observable-agent` | Instruments the validators and the vault for cost + accuracy metrics. |

## License

MIT — see [LICENSE](../../../LICENSE).
