# Hybrid Agent

Chapter 16 — [`Future: Scalable, Self-Evolving`](../../ch16-future-scalable-evolving/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch16-future-scalable-evolving/hybrid-agent`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch16-future-scalable-evolving/hybrid-agent).

Planned stack: **openai, mcp, sqlite3 (stdlib)**.

## What it demonstrates

The orchestrator + reflection + schemas + LLM client, ported against OpenAI-via-OpenRouter; an MCP server on Streamable HTTP via FastMCP (`transport="streamable-http"`); a `sqlite3` stdlib seeded database; and `LocalSandbox` (a `subprocess.run` with timeout + cwd jail) as the only sandbox implementation.

## Simplifications vs the TypeScript version

- The Kubernetes tier is dropped entirely: no `bin/kind`, no `KubernetesSandbox`, no `tests/e2e/k8s-*` — `LocalSandbox` only (documented here, per plan §6 / Appendix B scope).
- The three-tier test split (offline / live API / full E2E) becomes two tiers: offline and live API.

## Status

Scaffold only — no implementation yet. `src/` and `tests/` are placeholders (each holds a `.gitkeep`).
Implementation lands per `PYTHON-PHP-REPLICATION-PLAN.md`'s execution phases (see the plan's §8 table for
this chapter's phase and gating dependencies).

## Run offline

```bash
uv run python examples/ch16-future-scalable-evolving/hybrid-agent/src/main.py     # pending implementation
```

Offline runs use the deterministic fallback described in the repo root README — no API key required.

## Run live

```bash
cp examples/ch16-future-scalable-evolving/hybrid-agent/.env.example examples/ch16-future-scalable-evolving/hybrid-agent/.env
# edit examples/ch16-future-scalable-evolving/hybrid-agent/.env with real keys
uv run python examples/ch16-future-scalable-evolving/hybrid-agent/src/main.py     # pending implementation
```

## Test

```bash
uv run pytest examples/ch16-future-scalable-evolving/hybrid-agent                 # pending implementation; offline + keyless by default
uv run pytest examples/ch16-future-scalable-evolving/hybrid-agent -m live         # live suite, requires real keys in .env
```

## Environment variables

- `OPENROUTER_API_KEY` — Required for live runs and live tests. (required for live mode)
- `OPENROUTER_MODEL` — Overrides the default OpenRouter model.
- `MCP_ENDPOINT` — Where the Streamable-HTTP MCP server is reachable.
- `TOKEN_BUDGET` — Hard token budget for the orchestrator loop.
- `MAX_ITER` — Hard iteration budget for the orchestrator loop.
