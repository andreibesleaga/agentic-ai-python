# Concierge Vendor

Chapter 11 — [`Agent-to-Agent (A2A) Protocol`](../../ch11-a2a-protocol/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch11-a2a-protocol/concierge-vendor`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch11-a2a-protocol/concierge-vendor).

Planned stack: **Python stdlib only (+ optional OpenRouter)**.

## What it demonstrates

A wire-format-faithful A2A v1.0 port using only the Python standard library: `http.server.ThreadingHTTPServer` as the vendor, exposing `GET /.well-known/agent-card.json` and bearer-gated JSON-RPC 2.0 at `POST /a2a` (`message/send` and SSE-streamed `message/stream`); a concierge client reads the SSE frames via `urllib.request`.

## Simplifications vs the TypeScript version

- Zero third-party dependencies, matching the TypeScript original's zero-dep `node:http` port.
- Server tests bind an ephemeral port (port 0) and poll for readiness — never a fixed port or a sleep.

## Status

Scaffold only — no implementation yet. `src/` and `tests/` are placeholders (each holds a `.gitkeep`).
Implementation lands per `PYTHON-PHP-REPLICATION-PLAN.md`'s execution phases (see the plan's §8 table for
this chapter's phase and gating dependencies).

## Run offline

```bash
uv run python examples/ch11-a2a-protocol/concierge-vendor/src/main.py     # pending implementation
```

Offline runs use the deterministic fallback described in the repo root README — no API key required.

## Run live

```bash
cp examples/ch11-a2a-protocol/concierge-vendor/.env.example examples/ch11-a2a-protocol/concierge-vendor/.env
# edit examples/ch11-a2a-protocol/concierge-vendor/.env with real keys
uv run python examples/ch11-a2a-protocol/concierge-vendor/src/main.py     # pending implementation
```

## Test

```bash
uv run pytest examples/ch11-a2a-protocol/concierge-vendor                 # pending implementation; offline + keyless by default
uv run pytest examples/ch11-a2a-protocol/concierge-vendor -m live         # live suite, requires real keys in .env
```

## Environment variables

- `VENDOR_BEARER_TOKEN` — Bearer token the concierge presents to the vendor.
- `VENDOR_PORT` — Port the vendor server listens on.
- `OPENROUTER_API_KEY` — Enables LLM-generated artifact text. Offline: deterministic template.
- `OPENROUTER_MODEL` — Overrides the OpenRouter model.
