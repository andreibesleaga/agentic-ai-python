# Agent Console

Chapter 2 — [`Setting Up the Practitioner's Environment`](../../ch02-environment/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch02-environment/agent-console`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch02-environment/agent-console).

Planned stack: **Python stdlib only**.

## What it demonstrates

A stdlib-only environment-readiness CLI: reports the Python runtime version, checks which of the expected API-key environment variables are set, and optionally probes connectivity to their providers.

## Simplifications vs the TypeScript version

- Replaces the pnpm + Turborepo + Dev Container + Ollama monorepo with a single dependency-free script — the pattern being taught (environment readiness checks) doesn't need a workspace to demonstrate it.
- No Continue/Ollama config, no Dev Container definition.

## Status

Scaffold only — no implementation yet. `src/` and `tests/` are placeholders (each holds a `.gitkeep`).
Implementation lands per `PYTHON-PHP-REPLICATION-PLAN.md`'s execution phases (see the plan's §8 table for
this chapter's phase and gating dependencies).

## Run offline

```bash
uv run python examples/ch02-environment/agent-console/src/main.py     # pending implementation
```

Offline runs use the deterministic fallback described in the repo root README — no API key required.

## Run live

```bash
cp examples/ch02-environment/agent-console/.env.example examples/ch02-environment/agent-console/.env
# edit examples/ch02-environment/agent-console/.env with real keys
uv run python examples/ch02-environment/agent-console/src/main.py     # pending implementation
```

## Test

```bash
uv run pytest examples/ch02-environment/agent-console                 # pending implementation; offline + keyless by default
uv run pytest examples/ch02-environment/agent-console -m live         # live suite, requires real keys in .env
```

## Environment variables

- `ANTHROPIC_API_KEY` — Probed if present; not required.
- `OPENAI_API_KEY` — Probed if present; not required.
- `GOOGLE_API_KEY` — Probed if present; not required.
- `OPENROUTER_API_KEY` — Probed if present; not required.
