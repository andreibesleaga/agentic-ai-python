# Customer Support

Chapter 1 — [`The Agentic AI Landscape`](../../ch01-landscape/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch01-landscape/customer-support`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch01-landscape/customer-support).

Planned stack: **anthropic**.

## What it demonstrates

A simplified supervisor-pattern CLI: a `Supervisor` triages a customer message and routes it to `triage` / `billing` / `technical` worker agents (system prompt plus an optional order-lookup tool over an in-memory fixture dict). Routing uses the LLM when a key is set, a keyword table offline.

## Simplifications vs the TypeScript version

- Monorepo, Next.js, CopilotKit, and MCP wiring dropped in favor of a single supervisor CLI (~300-400 LOC), matching the plan's "customer-support-cli" redesign.
- Deliberately no LangGraph here — Chapter 17's `AgenticMedicalImagingHelper` is where this replica showcases LangGraph's Python port instead.

## Status

Scaffold only — no implementation yet. `src/` and `tests/` are placeholders (each holds a `.gitkeep`).
Implementation lands per `PYTHON-PHP-REPLICATION-PLAN.md`'s execution phases (see the plan's §8 table for
this chapter's phase and gating dependencies).

## Run offline

```bash
uv run python examples/ch01-landscape/customer-support/src/main.py     # pending implementation
```

Offline runs use the deterministic fallback described in the repo root README — no API key required.

## Run live

```bash
cp examples/ch01-landscape/customer-support/.env.example examples/ch01-landscape/customer-support/.env
# edit examples/ch01-landscape/customer-support/.env with real keys
uv run python examples/ch01-landscape/customer-support/src/main.py     # pending implementation
```

## Test

```bash
uv run pytest examples/ch01-landscape/customer-support                 # pending implementation; offline + keyless by default
uv run pytest examples/ch01-landscape/customer-support -m live         # live suite, requires real keys in .env
```

## Environment variables

- `ANTHROPIC_API_KEY` — Routing LLM. Offline: keyword-table routing.
