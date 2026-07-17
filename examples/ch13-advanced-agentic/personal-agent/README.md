# Personal Agent

Chapter 13 — [`OS-Level Personal Agents`](../../ch13-advanced-agentic/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch13-advanced-agentic/personal-agent`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch13-advanced-agentic/personal-agent).

Planned stack: **anthropic, mcp (+ optional python-telegram-bot)**.

## What it demonstrates

An Anthropic vision + tool-use personal agent with its own minimal filesystem MCP server (`src/fs_mcp.py`, FastMCP, sandboxed to a workspace directory) spawned over stdio; a CLI channel is always available, a Telegram channel behind the optional `python-telegram-bot` extra; includes a port of the budget tracker, pairing, and telemetry.

## Simplifications vs the TypeScript version

- Telegram is optional (`TELEGRAM_BOT_TOKEN` unset -> CLI-only), matching the TypeScript grammY behavior.
- The fs MCP server is this example's own small server (not the npm reference filesystem server), same as the TypeScript original's `fs-mcp.ts`.

## Status

Scaffold only — no implementation yet. `src/` and `tests/` are placeholders (each holds a `.gitkeep`).
Implementation lands per `PYTHON-PHP-REPLICATION-PLAN.md`'s execution phases (see the plan's §8 table for
this chapter's phase and gating dependencies).

## Run offline

```bash
uv run python examples/ch13-advanced-agentic/personal-agent/src/main.py     # pending implementation
```

Offline runs use the deterministic fallback described in the repo root README — no API key required.

## Run live

```bash
cp examples/ch13-advanced-agentic/personal-agent/.env.example examples/ch13-advanced-agentic/personal-agent/.env
# edit examples/ch13-advanced-agentic/personal-agent/.env with real keys
uv run python examples/ch13-advanced-agentic/personal-agent/src/main.py     # pending implementation
```

## Test

```bash
uv run pytest examples/ch13-advanced-agentic/personal-agent                 # pending implementation; offline + keyless by default
uv run pytest examples/ch13-advanced-agentic/personal-agent -m live         # live suite, requires real keys in .env
```

## Environment variables

- `AGENT_HOME` — The only directory the agent may read/write (MCP sandbox boundary).
- `ANTHROPIC_API_KEY` — Offline: deterministic scripted two-turn trace.
- `ANTHROPIC_MODEL` — Overrides the default Anthropic model.
- `TELEGRAM_BOT_TOKEN` — Enables the Telegram channel (optional extra). Unset -> CLI only.
- `BUDGET_MAX_TOKENS` — Per-run token budget.
- `BUDGET_MAX_ITERATIONS` — Per-run iteration budget.
- `BUDGET_MAX_WALLCLOCK_MS` — Per-run wall-clock budget.
