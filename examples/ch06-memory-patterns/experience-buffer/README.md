# Experience Buffer

Chapter 6 — [`Perception and Cognitive Memory Patterns`](../../ch06-memory-patterns/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch06-memory-patterns/experience-buffer`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch06-memory-patterns/experience-buffer).

Planned stack: **none (stdlib only)**.

## What it demonstrates

A SumTree prioritized-replay buffer with JSON persistence — a direct 1:1, dependency-free port including the full buffer test suite.

## Simplifications vs the TypeScript version

- None — direct 1:1 port, same as the TypeScript original (both the Python and PHP replicas ship this chapter as an exact, TRIVIAL port per the replication plan).

## Status

Scaffold only — no implementation yet. `src/` and `tests/` are placeholders (each holds a `.gitkeep`).
Implementation lands per `PYTHON-PHP-REPLICATION-PLAN.md`'s execution phases (see the plan's §8 table for
this chapter's phase and gating dependencies).

## Run offline

```bash
uv run python examples/ch06-memory-patterns/experience-buffer/src/main.py     # pending implementation
```

Offline runs use the deterministic fallback described in the repo root README — no API key required.

## Run live

```bash
cp examples/ch06-memory-patterns/experience-buffer/.env.example examples/ch06-memory-patterns/experience-buffer/.env
# edit examples/ch06-memory-patterns/experience-buffer/.env with real keys
uv run python examples/ch06-memory-patterns/experience-buffer/src/main.py     # pending implementation
```

## Test

```bash
uv run pytest examples/ch06-memory-patterns/experience-buffer                 # pending implementation; offline + keyless by default
uv run pytest examples/ch06-memory-patterns/experience-buffer -m live         # live suite, requires real keys in .env
```

## Environment variables

- None. This example has no external dependencies and no LLM/API calls.
