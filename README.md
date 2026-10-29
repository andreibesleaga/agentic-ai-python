# Agentic AI Python

> **This repository is the experimental Python translation of
> [`agentic-ai-architectures`](https://github.com/andreibesleaga/agentic-ai-architectures)**,
> the companion code for the Wiley book
> [*Agentic AI Architectures: Multi-Agent System Patterns with TypeScript*](https://agenticaiarchitectures.com)
> (2026) by Andrei Besleaga.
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
original. Theory chapters (3, 10) keep their pattern-dictionary READMEs *and* ship a runnable
sampler, mirroring the TypeScript repo. Chapter 9 (`kaiban-distributed`, ~28.8k LOC distributed
actor platform) is excluded — see its README for why. Chapter 17 ships the runnable
`AgenticMedicalImagingHelper` project (kept in its original PascalCase name, matching the
print-locked TypeScript directory).

## Quick start

```bash
uv sync --all-extras --dev                                        # once
uv run python examples/ch03-agentic-patterns/patterns-sampler/src/main.py   # run any example
uv run pytest examples/ch03-agentic-patterns/patterns-sampler/tests -q      # test it
./scripts/smoke.sh < /dev/null                                    # every entry point, keyless
```

Close stdin for the smoke run (`< /dev/null`) when you start it from an interactive terminal:
the `examples/ch13-advanced-agentic/personal-agent` entry point otherwise waits for terminal
input until the script's 120-second timeout and is reported as failed. CI is not affected.

Everything runs with **no API keys**. To go live, copy an example's `.env.example` to `.env` in
that example's directory and fill in real keys (`.env` is gitignored repo-wide).

## Quick map

| Ch | Folder | Runnable | Stack |
| -- | ------ | -------- | ----- |
| 1  | [`ch01-landscape`](examples/ch01-landscape/) | 3 sub-projects: `eco-pharma-redesigner`, `enterprise-risk-auditor`, `customer-support` | `google-genai` (eco-pharma) · `openai`+`httpx` (risk-auditor) · `openai` via OpenRouter (customer-support) |
| 2  | [`ch02-environment`](examples/ch02-environment/) | `agent-console` | Python stdlib only |
| 3  | [`ch03-agentic-patterns`](examples/ch03-agentic-patterns/) | `patterns-sampler` — 8 minimal pattern demos (Five-Step Loop, Reflection, Tool Use, Planning-DAG, Supervisor, Evaluator-Optimizer, Routing, Handoff) | `openai` via OpenRouter + `pydantic` (zero framework, offline-deterministic mock) |
| 4  | [`ch04-agentic-shift`](examples/ch04-agentic-shift/) | `research-loop` | `anthropic` SDK |
| 5  | [`ch05-agentic-data`](examples/ch05-agentic-data/) | `memory-data` | `openai` + `pydantic` |
| 6  | [`ch06-memory-patterns`](examples/ch06-memory-patterns/) | `experience-buffer` | `pydantic` (SumTree + JSON persistence) |
| 7  | [`ch07-reasoning-decision-patterns`](examples/ch07-reasoning-decision-patterns/) | `validation-reasoning-loop` | `pydantic` + `httpx` (optional OpenRouter; vendors ch06 buffer) |
| 8  | [`ch08-kanban-pattern`](examples/ch08-kanban-pattern/) | `multi-agent-etl` | `openai` (from-scratch kanban framework — no KaibanJS equivalent) |
| 9  | [`ch09-distributed-actor-model`](examples/ch09-distributed-actor-model/) | Excluded (`kaiban-distributed` not ported — see README) | Excluded — see README |
| 10  | [`ch10-team-archetypes`](examples/ch10-team-archetypes/) | `archetype-arena` — hierarchical vs consensus vs round-robin vs blackboard on one ticket batch, with metrics | `openai` via OpenRouter + `pydantic` (zero framework, offline-deterministic mock) |
| 11  | [`ch11-a2a-protocol`](examples/ch11-a2a-protocol/) | `concierge-vendor` | Python stdlib only (+ optional OpenRouter) |
| 12  | [`ch12-mcp-protocol`](examples/ch12-mcp-protocol/) | `enterprise-telemetry` | official `mcp` SDK (FastMCP, stdio) |
| 13  | [`ch13-advanced-agentic`](examples/ch13-advanced-agentic/) | `personal-agent` | `anthropic` + `mcp` (+ optional `python-telegram-bot`) |
| 14  | [`ch14-observability-testing-economics`](examples/ch14-observability-testing-economics/) | `observable-agent` | `openai` + `anthropic` via OpenRouter + `opentelemetry-sdk` |
| 15  | [`ch15-governance`](examples/ch15-governance/) | `compliance-proxy` | FastAPI + uvicorn + `pyjwt` + `pyyaml` |
| 16  | [`ch16-future-scalable-evolving`](examples/ch16-future-scalable-evolving/) | `hybrid-agent` | `openai` via OpenRouter + `mcp` (Streamable HTTP) + `sqlite3` |
| 17  | [`ch17-ethics-alignment-sustainability`](examples/ch17-ethics-alignment-sustainability/) | `AgenticMedicalImagingHelper` | `langgraph` + `google-genai` + `Pillow` |

## Status

**All 18 examples are implemented, tested and runnable.** Every chapter of the book that ships code
in the TypeScript repo ships code here, with its own README, `docs/PRODUCT.md`, `llms.txt`,
`.env.example`, `src/` and `tests/`. Chapter 9 remains a documented exclusion.

Each port aims at behavioural fidelity to the TypeScript original — same module split, same
constants, same prompts, same test cases — with deviations listed explicitly in every example's
*Simplifications vs the TypeScript version* section. Where a port could be checked against the
original directly it was: Chapter 11's A2A vendor and concierge were run **against the TypeScript
implementations in both directions**, and their agent-card and SSE payloads compared byte-for-byte.

## Known differences from the TypeScript original

[KNOWN-DIFFERENCES.md](./KNOWN-DIFFERENCES.md) collects the repo-wide divergences (mandatory
keyless-offline mode, dependency floors instead of exact pins, no ported frontends), the libraries
with no Python equivalent, the equivalences that were verified against the TypeScript directly, and
the handful of deliberate divergences. Per-example detail lives in each example's
*Simplifications vs the TypeScript version* section.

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
| Python | 3.11+ | CI matrix runs 3.11, 3.12, 3.13 and 3.14; verified locally on 3.14.5 |
| [uv](https://docs.astral.sh/uv/) | latest | dependency management + `uv run` task runner |
| pytest | ≥ 9.1 (via `uv sync`) | `testpaths = ["examples"]`; `live` marker excluded by default |
| ruff | ≥ 0.15 (via `uv sync`) | lint, `uv run ruff check .` — `E,F,I,UP,B,SIM,RET,C901`, max complexity 10 |
| mypy | ≥ 2.3 (via `uv sync`) | advisory type-checking, not enforced in CI |

Unlike the print-locked TypeScript repo, dependencies here are declared as **lower bounds**, not
exact pins: readers should get current, maintained SDKs. `uv.lock` pins the exact set this tree was
verified against, so a clone reproduces today's build, while `uv lock --upgrade` moves the repo
forward and CI proves it still passes.

`uv.lock` is the reproducible surface of this repo: `uv sync --frozen --all-extras --dev` is the
supported install and gives you exactly the dependency set the counts below were verified against
(CI installs with `--locked`, which additionally fails if the lockfile has drifted from
`pyproject.toml`). `uv lock --upgrade` is a maintainer operation, not something a reader needs to
run. `main` is frozen to the book, like the TypeScript repo; later fixes land on the `updates`
branch.

CI (`.github/workflows/ci.yml`) runs on every push and pull request to `main`, every Monday at
06:30 UTC, and on manual dispatch. The `test` job runs on Python 3.11, 3.12, 3.13 and 3.14:
`uv sync --locked --all-extras --dev`, `uv run ruff check .`, one pytest process per example (an
example whose suite collects no tests fails the job), then `./scripts/smoke.sh`. The `audit` job
exports the locked dependency set, extras and the dev group included (`uv export --frozen`), and
fails on any known vulnerability (`uvx pip-audit --strict`); because the advisory database changes,
the weekly run can turn red on an unchanged tree.

_Last full verification: 2026-10-21, after a full `uv lock --upgrade`, on Python 3.11 and 3.14 —
**942 tests pass** across all 18 example suites with **no API keys set** (one pytest process per
example), `uv run ruff check .` is clean repo-wide, and
`./scripts/smoke.sh` runs all 18 CLI entry points to exit 0 with every provider key explicitly
unset. Live suites (`-m live`) are excluded from that count and from CI; they are run locally
against real keys._

## License

MIT — see [LICENSE](./LICENSE). Sub-projects that carry their own LICENSE file would override this
one for code in that folder (none currently do). Same copyright holder as the TypeScript original.
