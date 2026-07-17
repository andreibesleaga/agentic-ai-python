# Research Loop

Chapter 4 — [`The Agentic Shift`](../../ch04-agentic-shift/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch04-agentic-shift/research-loop`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch04-agentic-shift/research-loop).

Planned stack: **anthropic**.

## What it demonstrates

An autonomous ReAct research agent built directly on the `anthropic` SDK (no orchestration framework): a Thought -> Act -> Observe loop with tool-calling, mocked web search, and JSON-file checkpoints so a crashed or interrupted run can resume.

## Simplifications vs the TypeScript version

- Direct 1:1 port of the loop/tools/checkpoint/main module split; behavior mirrors `tests/loop.test.ts` via an injectable fake Anthropic client.

## Status

Scaffold only — no implementation yet. `src/` and `tests/` are placeholders (each holds a `.gitkeep`).
Implementation lands per `PYTHON-PHP-REPLICATION-PLAN.md`'s execution phases (see the plan's §8 table for
this chapter's phase and gating dependencies).

## Run offline

```bash
uv run python examples/ch04-agentic-shift/research-loop/src/main.py     # pending implementation
```

Offline runs use the deterministic fallback described in the repo root README — no API key required.

## Run live

```bash
cp examples/ch04-agentic-shift/research-loop/.env.example examples/ch04-agentic-shift/research-loop/.env
# edit examples/ch04-agentic-shift/research-loop/.env with real keys
uv run python examples/ch04-agentic-shift/research-loop/src/main.py     # pending implementation
```

## Test

```bash
uv run pytest examples/ch04-agentic-shift/research-loop                 # pending implementation; offline + keyless by default
uv run pytest examples/ch04-agentic-shift/research-loop -m live         # live suite, requires real keys in .env
```

## Environment variables

- `ANTHROPIC_API_KEY` — Required for live runs and live (integration) tests. (required for live mode)
- `MODEL` — Overrides the default Anthropic model.
- `THREAD_ID` — Checkpoint thread id; generated per-run if unset.
- `CHECKPOINT_DIR` — Defaults to ./checkpoints.
