# Validation Reasoning Loop

Chapter 7 — [`Reasoning and Decision Patterns`](../../ch07-reasoning-decision-patterns/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch07-reasoning-decision-patterns/validation-reasoning-loop`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch07-reasoning-decision-patterns/validation-reasoning-loop).

Planned stack: **none (+ optional httpx for OpenRouter)**.

## What it demonstrates

A propose -> validate -> score -> execute -> reflect reasoning loop. Vendors the ported Chapter 6 `experience-buffer` code into its own `src/buffer.py` (mirrors the TypeScript original's vendoring of `buffer.ts`), and calls OpenRouter for the plan proposer when a key is set.

## Simplifications vs the TypeScript version

- Same vendoring approach as the TypeScript version: `src/buffer.py` is a copied, self-contained duplicate of the ch06 buffer, not an import — keeps the example standalone rather than a workspace dependency.
- Implementation gate: this example's port lands only after ch06's buffer port (documented dependency, not a runtime one).

## Status

Scaffold only — no implementation yet. `src/` and `tests/` are placeholders (each holds a `.gitkeep`).
Implementation lands per `PYTHON-PHP-REPLICATION-PLAN.md`'s execution phases (see the plan's §8 table for
this chapter's phase and gating dependencies).

## Run offline

```bash
uv run python examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/src/main.py     # pending implementation
```

Offline runs use the deterministic fallback described in the repo root README — no API key required.

## Run live

```bash
cp examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/.env.example examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/.env
# edit examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/.env with real keys
uv run python examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/src/main.py     # pending implementation
```

## Test

```bash
uv run pytest examples/ch07-reasoning-decision-patterns/validation-reasoning-loop                 # pending implementation; offline + keyless by default
uv run pytest examples/ch07-reasoning-decision-patterns/validation-reasoning-loop -m live         # live suite, requires real keys in .env
```

## Environment variables

- `OPENROUTER_API_KEY` — Enables the LLM-driven plan proposer. Offline: deterministic scripted proposer.
- `OPENROUTER_MODEL` — Overrides the OpenRouter model used by the proposer.
