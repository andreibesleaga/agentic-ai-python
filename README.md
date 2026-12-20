# Agentic AI Python

> **This repository is the experimental Python translation of
> [`agentic-ai-architectures`](https://github.com/andreibesleaga/agentic-ai-architectures)**,
> the companion code for the Wiley book
> [*Agentic AI Architectures: Multi-Agent System Patterns with TypeScript*](https://agenticaiarchitectures.com)
> (2026) by Andrei N. Besleaga.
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
>
> **Branches:** `main` is the released state and is locked. Same-major dependency updates and fixes
> land first on the [`updates`](https://github.com/andreibesleaga/agentic-ai-python/tree/updates)
> branch (`git switch updates` in a clone); `main` moves to it at each erratum release.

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
uv sync --frozen --all-extras --dev                               # once
uv run python examples/ch03-agentic-patterns/patterns-sampler/src/main.py   # run any example
uv run pytest examples/ch03-agentic-patterns/patterns-sampler/tests -q      # test it
./scripts/smoke.sh                                                # every entry point, keyless
```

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
| 12  | [`ch12-mcp-protocol`](examples/ch12-mcp-protocol/) | `enterprise-telemetry` | official `mcp` SDK (FastMCP, stdio) (+ optional OpenRouter) |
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
*Simplifications vs the TypeScript version* section. The equivalences that were checked
against the TypeScript original directly are listed in [KNOWN-DIFFERENCES.md](./KNOWN-DIFFERENCES.md).
Release history: [CHANGELOG.md](./CHANGELOG.md).

- [Failure modes](docs/FAILURE-MODES.md): what each example does when a call, an output or an input fails, and the test that shows it.

## Known differences from the TypeScript original

[KNOWN-DIFFERENCES.md](./KNOWN-DIFFERENCES.md) collects the repo-wide divergences (mandatory
keyless-offline mode, dependency pins not tied to the print, no ported frontends), the libraries
with no Python equivalent, the equivalences that were verified against the TypeScript directly, and
the handful of deliberate divergences. Per-example detail lives in each example's
*Simplifications vs the TypeScript version* section.

## Conventions

- **Offline-deterministic fallback invariant.** Every example's LLM/API touchpoints go through a
  single `llm`-style module per example: no key set -> deterministic template/fixture output; key
  present but the call fails -> the same deterministic fallback, never a crash. The two samplers,
  `patterns-sampler` and `archetype-arena`, are the exception: as in the TypeScript originals, live
  mode is opt-in and a failing live call raises. **Every test suite runs fully keyless and offline
  by default.**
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

| Tool | Version | Notes |
| ---- | ------- | ----- |
| Python | 3.11+ | CI matrix runs 3.11, 3.12, 3.13 and 3.14; verified locally on 3.14.5 |
| [uv](https://docs.astral.sh/uv/) | 0.11.19 (CI pins it) | dependency management + `uv run` task runner |
| pytest | 9.1.1 (via `uv sync`) | `testpaths = ["examples"]`; `live` marker excluded by default |
| ruff | 0.17.1 (via `uv sync`) | lint, `uv run ruff check .` — `E,F,I,UP,B,SIM,RET,C901`, max complexity 10 |
| mypy | 2.4.0 (via `uv sync`) | advisory type-checking, not enforced in CI |

Dependencies are **pinned exactly** (`==`) in `pyproject.toml` to the versions `uv.lock` resolves,
so the declared set is the verified set. Updates are same-major bumps, made on the `updates`
branch.

`uv.lock` is the reproducible surface of this repo: `uv sync --frozen --all-extras --dev` is the
supported install and gives you exactly the dependency set the counts below were verified against
(CI installs with `--locked`, which additionally fails if the lockfile has drifted from
`pyproject.toml`). Changing a pin and running `uv lock` is a maintainer operation, not something a
reader needs to do. `main` is the released state (the newest `v1.x` tag; first release `v1.0.0`, 1 Dec 2026) and is locked; it moves
only by a fast-forward from `updates` when an erratum is released. All pull requests target `updates`.

CI (`.github/workflows/ci.yml`) runs on every push and pull request to `updates` and on
manual dispatch. The `test` job runs on Python 3.11, 3.12, 3.13 and 3.14:
`uv sync --locked --all-extras --dev`, `uv run ruff check .`, one pytest process per example (an
example whose suite collects no tests fails the job), then `./scripts/smoke.sh`. The `audit` job
exports the locked dependency set, extras and the dev group included (`uv export --frozen`), and
fails on any known vulnerability (`uvx pip-audit==2.10.1 --strict`); because the advisory database
changes, a run can turn red on an unchanged tree. Since 11 Dec 2026 the job carries one dated
exception: four advisories on `orjson` 3.13.0 (`PYSEC-2026-4403` to `PYSEC-2026-4406`), for which no
fixed release exists; `langgraph-sdk` and `langsmith` require the package. The exception ends on
31 Jan 2027 and is removed as soon as the lockfile holds a fixed `orjson`; every other advisory
still fails the job.

Once a quarter Dependabot opens one grouped pull request against `updates` per ecosystem (`uv`, same
major only, and GitHub Actions; releases at least 7 days old), and
`.github/workflows/weekly.yml` still starts that CI workflow on `updates` every Monday. A failed weekly run opens an
issue assigned to the maintainer; a later green run closes it. In that scheduled run a new advisory is
reported as a warning and is cleared at the next quarterly update; on every push and pull request the
audit must pass. `main` is locked, so both files are
read from `main`.

_Last full verification: 2026-10-30, on Python 3.11.15 and 3.14.5 — **960 tests pass** across all
18 example suites with **no API keys set** (one pytest process per example; 2 more `personal-agent`
tests cover the no-`telegram`-extra path and skip when the extra is installed, as with
`--all-extras`), `uv run ruff check .` is clean repo-wide, and
`./scripts/smoke.sh` runs all 18 CLI entry points to exit 0 with every provider key explicitly
unset. Live suites (`-m live`) are excluded from that count and from CI; they are run locally
against real keys._

## License

MIT — see [LICENSE](./LICENSE). Sub-projects that carry their own LICENSE file would override this
one for code in that folder (none currently do). Same copyright holder as the TypeScript original,
who relicensed the ported `AgenticMedicalImagingHelper` from GPL v3 to MIT for this port.

## Using these examples beyond learning

This is teaching code for the book, not a product. Whoever uses an example in a service is its deployer under the EU AI Act; whoever places it on the market or puts it into service under their own name is also its provider (Article 3(3) and 3(4)). Article 50 (in force since 2 August 2026) means telling people they are talking to an AI system and marking generated content. Article 4 is AI literacy. Use no real personal data (GDPR). The security notes are in [`SECURITY.md`](./SECURITY.md) and the failure behaviours in [`docs/FAILURE-MODES.md`](./docs/FAILURE-MODES.md). This is not legal advice.
