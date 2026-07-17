# Enterprise Telemetry

Chapter 12 — [`The Model Context Protocol`](../../ch12-mcp-protocol/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch12-mcp-protocol/enterprise-telemetry`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch12-mcp-protocol/enterprise-telemetry).

Planned stack: **mcp, pydantic**.

## What it demonstrates

The canonical MCP port: an `mcp` FastMCP server exposing one tool, `fetch_customer_telemetry` (`customer_id: str` >=5 chars, `include_billing: bool` optional), returning a text summary plus a JSON dump with in-band errors (never raised exceptions); a client spawns the server over stdio via `mcp.client.stdio` and calls `list_tools` / `call_tool`.

## Simplifications vs the TypeScript version

- `new Date().toISOString()` becomes a fixed timestamp gated behind a `TELEMETRY_FAKE_NOW` env var for deterministic tests — same technique as the TypeScript original.

## Status

Scaffold only — no implementation yet. `src/` and `tests/` are placeholders (each holds a `.gitkeep`).
Implementation lands per `PYTHON-PHP-REPLICATION-PLAN.md`'s execution phases (see the plan's §8 table for
this chapter's phase and gating dependencies).

## Run offline

```bash
uv run python examples/ch12-mcp-protocol/enterprise-telemetry/src/main.py     # pending implementation
```

Offline runs use the deterministic fallback described in the repo root README — no API key required.

## Run live

```bash
cp examples/ch12-mcp-protocol/enterprise-telemetry/.env.example examples/ch12-mcp-protocol/enterprise-telemetry/.env
# edit examples/ch12-mcp-protocol/enterprise-telemetry/.env with real keys
uv run python examples/ch12-mcp-protocol/enterprise-telemetry/src/main.py     # pending implementation
```

## Test

```bash
uv run pytest examples/ch12-mcp-protocol/enterprise-telemetry                 # pending implementation; offline + keyless by default
uv run pytest examples/ch12-mcp-protocol/enterprise-telemetry -m live         # live suite, requires real keys in .env
```

## Environment variables

- `OPENROUTER_API_KEY` — Enables LLM-generated summary text. Offline: deterministic template.
- `OPENROUTER_MODEL` — Overrides the OpenRouter model.
- `TELEMETRY_FAKE_NOW` — Fixes the reported timestamp for deterministic tests.
