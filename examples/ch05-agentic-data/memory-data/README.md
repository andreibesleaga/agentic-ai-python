# Memory Data

Chapter 5 — [`The Agentic Data Stack`](../../ch05-agentic-data/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch05-agentic-data/memory-data`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch05-agentic-data/memory-data).

Planned stack: **openai, pydantic**.

## What it demonstrates

A `HybridMemoryVault` pure-logic port (cosine similarity + exp(-0.00005*age) recency decay + importance weighting, alpha=0.70 beta=0.20 gamma=0.10) plus a structured-ingestion demo: OpenAI JSON-schema `response_format` + Pydantic replaces `generateObject`, and OpenAI embeddings (with a deterministic seeded pseudo-embedding offline fallback) replace `embed`.

## Simplifications vs the TypeScript version

- The Zod+Valibot dual-validation demo becomes Pydantic plus one hand-rolled validator function — a documented library-count reduction.
- Decay math takes an injectable `now` so tests are deterministic (no wall-clock dependence).

## Status

Scaffold only — no implementation yet. `src/` and `tests/` are placeholders (each holds a `.gitkeep`).
Implementation lands per `PYTHON-PHP-REPLICATION-PLAN.md`'s execution phases (see the plan's §8 table for
this chapter's phase and gating dependencies).

## Run offline

```bash
uv run python examples/ch05-agentic-data/memory-data/src/main.py     # pending implementation
```

Offline runs use the deterministic fallback described in the repo root README — no API key required.

## Run live

```bash
cp examples/ch05-agentic-data/memory-data/.env.example examples/ch05-agentic-data/memory-data/.env
# edit examples/ch05-agentic-data/memory-data/.env with real keys
uv run python examples/ch05-agentic-data/memory-data/src/main.py     # pending implementation
```

## Test

```bash
uv run pytest examples/ch05-agentic-data/memory-data                 # pending implementation; offline + keyless by default
uv run pytest examples/ch05-agentic-data/memory-data -m live         # live suite, requires real keys in .env
```

## Environment variables

- `OPENAI_API_KEY` — LLM structured output + embeddings. Offline: seeded pseudo-embedding + template output.
