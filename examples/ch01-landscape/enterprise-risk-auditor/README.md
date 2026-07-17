# Enterprise Risk Auditor

Chapter 1 — [`The Agentic AI Landscape`](../../ch01-landscape/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch01-landscape/enterprise-risk-auditor`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch01-landscape/enterprise-risk-auditor).

Planned stack: **openai, httpx**.

## What it demonstrates

A sequential CLI pipeline: web search (Tavily) -> page fetch (Firecrawl) -> LLM risk summary (OpenAI). The full agentic pipeline pattern from the chapter, minus the HITL approval-gate frontend.

## Simplifications vs the TypeScript version

- Next.js dashboard and HITL approval-gate UI dropped — the pipeline runs end-to-end as a CLI script.
- Offline mode: canned search results and local HTML fixtures replace Tavily/Firecrawl; a template replaces the LLM summary.

## Status

Scaffold only — no implementation yet. `src/` and `tests/` are placeholders (each holds a `.gitkeep`).
Implementation lands per `PYTHON-PHP-REPLICATION-PLAN.md`'s execution phases (see the plan's §8 table for
this chapter's phase and gating dependencies).

## Run offline

```bash
uv run python examples/ch01-landscape/enterprise-risk-auditor/src/main.py     # pending implementation
```

Offline runs use the deterministic fallback described in the repo root README — no API key required.

## Run live

```bash
cp examples/ch01-landscape/enterprise-risk-auditor/.env.example examples/ch01-landscape/enterprise-risk-auditor/.env
# edit examples/ch01-landscape/enterprise-risk-auditor/.env with real keys
uv run python examples/ch01-landscape/enterprise-risk-auditor/src/main.py     # pending implementation
```

## Test

```bash
uv run pytest examples/ch01-landscape/enterprise-risk-auditor                 # pending implementation; offline + keyless by default
uv run pytest examples/ch01-landscape/enterprise-risk-auditor -m live         # live suite, requires real keys in .env
```

## Environment variables

- `OPENAI_API_KEY` — Risk-summary LLM call. Offline: template summary.
- `TAVILY_API_KEY` — Web search. Offline: canned search-result fixtures.
- `FIRECRAWL_API_KEY` — Page-to-markdown fetch. Offline: local HTML fixtures.
