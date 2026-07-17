# Compliance Proxy

Chapter 15 — [`Security, Governance & Compliance`](../../ch15-governance/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch15-governance/compliance-proxy`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch15-governance/compliance-proxy).

Planned stack: **fastapi, uvicorn, pyjwt, pyyaml, httpx**.

## What it demonstrates

A FastAPI + uvicorn adapter over framework-agnostic pure-logic ports: policy engine, circuit breaker (injectable clock), audit logger, semantic firewall, YAML policy engine, sliding-window breaker, PII detector, file audit logger, encryption policy validator, heuristic firewall, and request pipeline — a JWT- and policy-gated reverse proxy in front of an upstream LLM API.

## Simplifications vs the TypeScript version

- Adapter-layer-only swap: Fastify -> FastAPI/uvicorn, `httpx.AsyncClient` for the upstream call; the domain/infrastructure/application logic ports ~1:1.
- The HTTPS-listener test is dropped — README states TLS terminates at a reverse proxy instead.

## Status

Scaffold only — no implementation yet. `src/` and `tests/` are placeholders (each holds a `.gitkeep`).
Implementation lands per `PYTHON-PHP-REPLICATION-PLAN.md`'s execution phases (see the plan's §8 table for
this chapter's phase and gating dependencies).

## Run offline

```bash
uv run python examples/ch15-governance/compliance-proxy/src/main.py     # pending implementation
```

Offline runs use the deterministic fallback described in the repo root README — no API key required.

## Run live

```bash
cp examples/ch15-governance/compliance-proxy/.env.example examples/ch15-governance/compliance-proxy/.env
# edit examples/ch15-governance/compliance-proxy/.env with real keys
uv run python examples/ch15-governance/compliance-proxy/src/main.py     # pending implementation
```

## Test

```bash
uv run pytest examples/ch15-governance/compliance-proxy                 # pending implementation; offline + keyless by default
uv run pytest examples/ch15-governance/compliance-proxy -m live         # live suite, requires real keys in .env
```

## Environment variables

- `UPSTREAM_API_KEY` — Key forwarded to the upstream LLM API. (required for live mode)
- `JWT_SECRET` — Signs/verifies bearer tokens (min 32 chars). Also used by scripts/generate-token. (required for live mode)
- `PORT` — Listen port. Default 8080.
- `UPSTREAM_URL` — Upstream API base URL.
- `POLICY_FILE` — YAML policy file path.
- `AUDIT_LOG_FILE` — Audit log output path.
- `CIRCUIT_BREAKER_THRESHOLD` — Failures before the breaker opens.
- `CIRCUIT_BREAKER_WINDOW_MS` — Breaker rolling window, in ms.
- `RATE_LIMIT_MAX` — Max requests per window.
- `RATE_LIMIT_WINDOW_MS` — Rate-limit window, in ms.
