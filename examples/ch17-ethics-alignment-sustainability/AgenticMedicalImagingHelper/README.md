# AgenticMedicalImagingHelper

Chapter 17 — [`Ethics, Alignment, Sustainability`](../../ch17-ethics-alignment-sustainability/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper).

Planned stack: **langgraph, langchain-core, google-genai, pillow**.

## What it demonstrates

A `langgraph` `StateGraph` with `Send` fan-out over a series of medical images (per-image analysis), fanning in to a per-series aggregation node, then a temporal-evolution synthesis node — a faithful Python port of the TypeScript LangGraph.js adapter (list-append reducers only). Vision calls via `google-genai`; image resize/encode via `Pillow`; `argparse` CLI entry point.

## Simplifications vs the TypeScript version

- State schema kept deliberately minimal (list-append reducers only) — LangGraph Python's `Send` semantics differ slightly from LangGraph.js.
- Clean-architecture layers (`domain/fairness`, `application/*`, `infrastructure/*`) port ~1:1; only the graph adapter and the vision/image libraries differ from TypeScript.

## Status

Scaffold only — no implementation yet. `src/` and `tests/` are placeholders (each holds a `.gitkeep`).
Implementation lands per `PYTHON-PHP-REPLICATION-PLAN.md`'s execution phases (see the plan's §8 table for
this chapter's phase and gating dependencies).

## Run offline

```bash
uv run python examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/src/main.py     # pending implementation
```

Offline runs use the deterministic fallback described in the repo root README — no API key required.

## Run live

```bash
cp examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/.env.example examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/.env
# edit examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/.env with real keys
uv run python examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/src/main.py     # pending implementation
```

## Test

```bash
uv run pytest examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper                 # pending implementation; offline + keyless by default
uv run pytest examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper -m live         # live suite, requires real keys in .env
```

## Environment variables

- `GOOGLE_API_KEY` — Gemini vision. Offline: fake Gemini client + fixture images.
- `GEMINI_MODEL` — Overrides the default Gemini model. Default: gemini-2.5-pro.
- `MAX_CONCURRENCY` — Max concurrent Gemini calls. Default: 5.
- `LOG_LEVEL` — Log verbosity. Default: info.
