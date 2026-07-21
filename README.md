# Agentic AI Python

> **This repository is the experimental Python translation of
> [`agentic-ai-architectures`](https://github.com/andreibesleaga/agentic-ai-architectures)**,
> the companion code for the Wiley book *Agentic AI Architectures: Multi-Agent System Patterns
> with TypeScript* (2026) by Andrei Besleaga.
>
> The printed book's code is TypeScript; this repo re-implements the same patterns and examples in
> Python so the concepts can be studied and reused outside the TS/JS ecosystem. It is **not**
> print-locked — Python tooling and dependency versions here may move ahead of the book's TS
> baseline. See the TypeScript original for the print-verified reference implementation, and the
> [`agentic-ai-php`](https://github.com/andreibesleaga/agentic-ai-php) sibling repo for the PHP
> translation.
>
> Author's GitHub: [andreibesleaga](https://github.com/andreibesleaga) — other related projects,
> software, and versions live there, including
> [Awesome Agentic AI JS/TS](https://github.com/andreibesleaga/awesome-agentic-ai-js) and
> [Awesome AI PHP](https://github.com/andreibesleaga/awesome-ai-php).

## Multi-Agent System Patterns — Python replica

Every example sits in its own folder under [`examples/`](./examples/), keyed to the book chapter
it accompanies, with the **exact same chapter numbers and example names** as the TypeScript
original. Theory chapters (3, 10) carry a short pointer README instead of runnable code. Chapter 9
(`kaiban-distributed`, ~28.8k LOC distributed actor platform) is excluded — see its README for why.
Chapter 17 ships both a theory pointer and the runnable `AgenticMedicalImagingHelper` project
(kept in its original PascalCase name, matching the print-locked TypeScript directory).

## Quick map

| Ch | Folder | Runnable | Planned stack |
| -- | ------ | -------- | ------------- |
| 1  | [`ch01-landscape`](examples/ch01-landscape/) | 3 sub-projects: `eco-pharma-redesigner`, `enterprise-risk-auditor`, `customer-support` | `google-genai` (eco-pharma) · `openai`+`httpx` (risk-auditor) · `anthropic` (customer-support) |
| 2  | [`ch02-environment`](examples/ch02-environment/) | `agent-console` | Python stdlib only |
| 3  | [`ch03-agentic-patterns`](examples/ch03-agentic-patterns/) | `patterns-sampler` — 8 minimal pattern demos (Five-Step Loop, Reflection, Tool Use, Planning-DAG, Supervisor, Evaluator-Optimizer, Routing, Handoff) | `openai` via OpenRouter + `pydantic` (zero framework, offline-deterministic mock) |
| 4  | [`ch04-agentic-shift`](examples/ch04-agentic-shift/) | `research-loop` | `anthropic` SDK |
| 5  | [`ch05-agentic-data`](examples/ch05-agentic-data/) | `memory-data` | `openai` + `pydantic` |
| 6  | [`ch06-memory-patterns`](examples/ch06-memory-patterns/) | `experience-buffer` | stdlib only (SumTree + JSON persistence) |
| 7  | [`ch07-reasoning-decision-patterns`](examples/ch07-reasoning-decision-patterns/) | `validation-reasoning-loop` | stdlib + optional OpenRouter (vendors ch06 buffer) |
| 8  | [`ch08-kanban-pattern`](examples/ch08-kanban-pattern/) | `multi-agent-etl` | `openai` (from-scratch kanban framework — no KaibanJS equivalent) |
| 9  | [`ch09-distributed-actor-model`](examples/ch09-distributed-actor-model/) | Excluded (`kaiban-distributed` not ported — see README) | Excluded — see README |
| 10  | [`ch10-team-archetypes`](examples/ch10-team-archetypes/) | `archetype-arena` — hierarchical vs consensus vs round-robin vs blackboard on one ticket batch, with metrics | `openai` via OpenRouter + `pydantic` (zero framework, offline-deterministic mock) |
| 11  | [`ch11-a2a-protocol`](examples/ch11-a2a-protocol/) | `concierge-vendor` | Python stdlib only (+ optional OpenRouter) |
| 12  | [`ch12-mcp-protocol`](examples/ch12-mcp-protocol/) | `enterprise-telemetry` | official `mcp` SDK (FastMCP, stdio) |
| 13  | [`ch13-advanced-agentic`](examples/ch13-advanced-agentic/) | `personal-agent` | `anthropic` + `mcp` (+ optional `python-telegram-bot`) |
| 14  | [`ch14-observability-testing-economics`](examples/ch14-observability-testing-economics/) | `observable-agent` | `openai` via OpenRouter + `opentelemetry-sdk` |
| 15  | [`ch15-governance`](examples/ch15-governance/) | `compliance-proxy` | FastAPI + uvicorn + `pyjwt` + `pyyaml` |
| 16  | [`ch16-future-scalable-evolving`](examples/ch16-future-scalable-evolving/) | `hybrid-agent` | `openai` via OpenRouter + `mcp` (Streamable HTTP) + `sqlite3` |
| 17  | [`ch17-ethics-alignment-sustainability`](examples/ch17-ethics-alignment-sustainability/) | `AgenticMedicalImagingHelper` | `langgraph` + `google-genai` + `Pillow` |

## Status

**This is the scaffold.** Every chapter directory, README, `.env.example`, and empty `src/` /
`tests/` placeholder exists; no implementation code has been written yet. Implementations land
in phases: pure-logic ports first (ch02, ch06, ch07), then single-LLM examples
(ch04, ch01 eco-pharma, ch01 risk-auditor, ch05, ch14), then protocol examples (ch11, ch12), then
the larger composites (ch01 customer-support, ch08, ch13, ch15, ch16, ch17).

## Conventions

- **Offline-deterministic fallback invariant.** Every example's LLM/API touchpoints go through a
  single `llm`-style module per example: no key set -> deterministic template/fixture output; key
  present but the call fails -> the same deterministic fallback, never a crash. **Every test suite
  runs fully keyless and offline by default.**
- **Live e2e is first-class, not an afterthought.** Each example also runs fully end-to-end with
  real provider keys supplied via a local, gitignored `.env` (copy the example's own
  `.env.example`). Live tests are marked with the `live` pytest marker and excluded by default
  (`addopts = -m "not live"` in `pyproject.toml`) — run them explicitly with `uv run pytest -m live`.
- **Determinism rules.** Anything time-based takes an injectable clock (no wall-clock dependence in
  default suites); server tests bind ephemeral ports and poll for readiness instead of sleeping; no
  live-network dependence in the default suite.
- **One pytest process per example.** Examples are import-isolated: each ships a self-contained
  `src/` whose top-level module names (`llm.py`, `trace.py`, …) may repeat across examples, with a
  per-example `tests/conftest.py` putting its own `src/` on `sys.path`. Run each example's suite as
  its own process (`uv run pytest examples/<ch>/<example>/tests`) — a single repo-wide `uv run
  pytest` would collide those module names across examples. CI does exactly this loop.
- **Vendoring over workspace deps.** Cross-chapter composition is shown by vendoring (copying) code
  between examples — e.g. Chapter 7 vendors a byte-identical copy of Chapter 6's
  `experience-buffer` into its own `src/buffer.py` — so every example stays independently runnable
  rather than wired through a shared package.
- **One root manifest.** A single `pyproject.toml` (uv-managed) covers all examples; there is no
  per-example `pyproject.toml`/lockfile — see `examples/README.md` for the chapter index and run
  recipes.

## Verified toolchain

| Tool | Minimum version | Notes |
| ---- | ---------------- | ----- |
| Python | 3.11+ | CI matrix runs 3.11 and 3.12 |
| [uv](https://docs.astral.sh/uv/) | latest | dependency management + `uv run` task runner |
| pytest | latest (via `uv sync`) | `testpaths = ["examples"]`; `live` marker excluded by default |
| ruff | latest (via `uv sync`) | lint, `uv run ruff check .` |
| mypy | latest (via `uv sync`) | advisory type-checking, not yet enforced in CI |

_This baseline is a scaffold-time target, not yet a verified-green build — no code has run yet.
Once examples are implemented, this section will be updated with an actual verification date and
test count, mirroring the TypeScript repo's "Verified build baseline" section._

## License

MIT — see [LICENSE](./LICENSE). Sub-projects that carry their own LICENSE file would override this
one for code in that folder (none currently do). Same copyright holder as the TypeScript original.
