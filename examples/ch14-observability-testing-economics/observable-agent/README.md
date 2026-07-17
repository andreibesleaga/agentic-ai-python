# Observable Agent

Chapter 14 — [`Observability, Testing, Economics`](../../ch14-observability-testing-economics/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch14-observability-testing-economics/observable-agent`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch14-observability-testing-economics/observable-agent).

Planned stack: **openai, opentelemetry-sdk**.

## What it demonstrates

A ReAct agent against OpenRouter (`openai` SDK with `base_url="https://openrouter.ai/api/v1"`) wrapped in a `CircuitBreaker` and a `Verifier` (deliberately a different model family — a Byzantine-consensus-flavored check), instrumented with `opentelemetry-sdk`'s `ConsoleSpanExporter` (OTLP endpoint optional, Traceloop dropped).

## Simplifications vs the TypeScript version

- Traceloop dropped in favor of plain OpenTelemetry Python with a console exporter; OTLP export is opt-in via an env var.

## Status

Scaffold only — no implementation yet. `src/` and `tests/` are placeholders (each holds a `.gitkeep`).
Implementation lands per `PYTHON-PHP-REPLICATION-PLAN.md`'s execution phases (see the plan's §8 table for
this chapter's phase and gating dependencies).

## Run offline

```bash
uv run python examples/ch14-observability-testing-economics/observable-agent/src/main.py     # pending implementation
```

Offline runs use the deterministic fallback described in the repo root README — no API key required.

## Run live

```bash
cp examples/ch14-observability-testing-economics/observable-agent/.env.example examples/ch14-observability-testing-economics/observable-agent/.env
# edit examples/ch14-observability-testing-economics/observable-agent/.env with real keys
uv run python examples/ch14-observability-testing-economics/observable-agent/src/main.py     # pending implementation
```

## Test

```bash
uv run pytest examples/ch14-observability-testing-economics/observable-agent                 # pending implementation; offline + keyless by default
uv run pytest examples/ch14-observability-testing-economics/observable-agent -m live         # live suite, requires real keys in .env
```

## Environment variables

- `OPENROUTER_API_KEY` — Required for live runs and live tests. (required for live mode)
- `OPENROUTER_MODEL_PRIMARY` — Primary agent model.
- `OPENROUTER_MODEL_SMALL` — Small/cheap model for routine steps.
- `OPENROUTER_MODEL_VERIFIER` — Deliberately a different model family than the primary.
- `OTEL_EXPORTER_OTLP_ENDPOINT` — Optional OTLP/HTTP receiver; unset -> console exporter only.
