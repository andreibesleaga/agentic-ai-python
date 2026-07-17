# Multi-Agent ETL

Chapter 8 — [`The Kanban Pattern`](../../ch08-kanban-pattern/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch08-kanban-pattern/multi-agent-etl`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch08-kanban-pattern/multi-agent-etl).

Planned stack: **openai**.

## What it demonstrates

A minimal from-scratch kanban framework (KaibanJS has no Python equivalent): `TaskStatus` / `WorkflowStatus` / `Agent` / `Task` / `Team` classes reproducing the 4-agent (Extraction Alpha/Beta, Transform Delta, QA Gamma) ETL workflow, including `{taskResult:taskN}` interpolation, `externalValidationRequired` -> workflow `BLOCKED` -> HITL `validate_task()` resume, and an ASCII kanban board renderer.

## Simplifications vs the TypeScript version

- KaibanJS itself is not ported — a ~250 LOC framework reproduces its observed behavior instead (same shape planned for the PHP replica).
- Data sources simplified to local fixtures (`samples/invoice.txt`, `samples/historical_pricing.csv`) read by two plain tool functions — no PdfSearch/Firecrawl tools.
- Offline mode: a deterministic fake LLM parses the fixtures so the reconciliation test always passes. This demonstrates board mechanics, not extraction quality — stated here to match the book's own framing.

## Status

Scaffold only — no implementation yet. `src/` and `tests/` are placeholders (each holds a `.gitkeep`).
Implementation lands per `PYTHON-PHP-REPLICATION-PLAN.md`'s execution phases (see the plan's §8 table for
this chapter's phase and gating dependencies).

## Run offline

```bash
uv run python examples/ch08-kanban-pattern/multi-agent-etl/src/main.py     # pending implementation
```

Offline runs use the deterministic fallback described in the repo root README — no API key required.

## Run live

```bash
cp examples/ch08-kanban-pattern/multi-agent-etl/.env.example examples/ch08-kanban-pattern/multi-agent-etl/.env
# edit examples/ch08-kanban-pattern/multi-agent-etl/.env with real keys
uv run python examples/ch08-kanban-pattern/multi-agent-etl/src/main.py     # pending implementation
```

## Test

```bash
uv run pytest examples/ch08-kanban-pattern/multi-agent-etl                 # pending implementation; offline + keyless by default
uv run pytest examples/ch08-kanban-pattern/multi-agent-etl -m live         # live suite, requires real keys in .env
```

## Environment variables

- `OPENAI_API_KEY` — Live-mode LLM extraction/transform/QA agents.
- `ANTHROPIC_API_KEY` — Only needed if an agent is switched to provider='anthropic'.
