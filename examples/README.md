# Examples

Companion code (Python replica) for **Agentic AI Architectures: Multi-Agent System Patterns with
TypeScript** (Besleaga, 2026). Mirrors the chapter/example directory layout of the TypeScript
original, [`agentic-ai-architectures`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples),
exactly — same chapter numbers, same example names, same theory/exclusion chapters.

Each subdirectory is keyed to a book chapter. Every runnable example is self-contained (own
README, own `.env.example`, own `src/` + `tests/`). Pick the chapter you care about.

> **Status:** all 18 examples are implemented, tested and runnable. Every one runs its full suite
> and its CLI entry point **with no API keys set**. Test counts below are keyless offline runs;
> `live`-marked tests are excluded from them.

## Chapter index

Run recipes are given from the repo root. Each example also has its own `README.md`,
`docs/PRODUCT.md` and `llms.txt`.

| Directory | Chapter | Example(s) | Tests | Offline run recipe |
|-----------|---------|-----------|------:|---------------------|
| [`ch01-landscape/`](./ch01-landscape/) | 1 — The Agentic AI Landscape | `eco-pharma-redesigner`, `enterprise-risk-auditor`, `customer-support` | 208 | `uv run pytest examples/ch01-landscape/<project>/tests` |
| [`ch02-environment/`](./ch02-environment/) | 2 — Setting Up the Practitioner's Environment | `agent-console` | 19 | `uv run pytest examples/ch02-environment/agent-console/tests` |
| [`ch03-agentic-patterns/`](./ch03-agentic-patterns/) | 3 — The Theory of Agentic Design Patterns | `patterns-sampler` (+ pattern dictionary) | 20 | `uv run pytest examples/ch03-agentic-patterns/patterns-sampler/tests` |
| [`ch04-agentic-shift/`](./ch04-agentic-shift/) | 4 — The Agentic Shift | `research-loop` | 62 | `uv run pytest examples/ch04-agentic-shift/research-loop/tests` |
| [`ch05-agentic-data/`](./ch05-agentic-data/) | 5 — The Agentic Data Stack | `memory-data` | 78 | `uv run pytest examples/ch05-agentic-data/memory-data/tests` |
| [`ch06-memory-patterns/`](./ch06-memory-patterns/) | 6 — Perception and Cognitive Memory Patterns | `experience-buffer` | 5 | `uv run pytest examples/ch06-memory-patterns/experience-buffer/tests` |
| [`ch07-reasoning-decision-patterns/`](./ch07-reasoning-decision-patterns/) | 7 — Reasoning and Decision Patterns | `validation-reasoning-loop` | 10 | `uv run pytest examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/tests` |
| [`ch08-kanban-pattern/`](./ch08-kanban-pattern/) | 8 — The Kanban Pattern | `multi-agent-etl` | 37 | `uv run pytest examples/ch08-kanban-pattern/multi-agent-etl/tests` |
| [`ch09-distributed-actor-model/`](./ch09-distributed-actor-model/) | 9 — The Distributed Actor Model | excluded (see README) | — | n/a — README.md |
| [`ch10-team-archetypes/`](./ch10-team-archetypes/) | 10 — Team Archetypes | `archetype-arena` (+ pattern dictionary) | 19 | `uv run pytest examples/ch10-team-archetypes/archetype-arena/tests` |
| [`ch11-a2a-protocol/`](./ch11-a2a-protocol/) | 11 — Agent-to-Agent (A2A) Protocol | `concierge-vendor` | 39 | `uv run pytest examples/ch11-a2a-protocol/concierge-vendor/tests` |
| [`ch12-mcp-protocol/`](./ch12-mcp-protocol/) | 12 — The Model Context Protocol | `enterprise-telemetry` | 13 | `uv run pytest examples/ch12-mcp-protocol/enterprise-telemetry/tests` |
| [`ch13-advanced-agentic/`](./ch13-advanced-agentic/) | 13 — OS-Level Personal Agents | `personal-agent` | 100 | `uv run pytest examples/ch13-advanced-agentic/personal-agent/tests` |
| [`ch14-observability-testing-economics/`](./ch14-observability-testing-economics/) | 14 — Observability, Testing, Economics | `observable-agent` | 18 | `uv run pytest examples/ch14-observability-testing-economics/observable-agent/tests` |
| [`ch15-governance/`](./ch15-governance/) | 15 — Security, Governance & Compliance | `compliance-proxy` | 121 | `uv run pytest examples/ch15-governance/compliance-proxy/tests` |
| [`ch16-future-scalable-evolving/`](./ch16-future-scalable-evolving/) | 16 — Future: Scalable, Self-Evolving | `hybrid-agent` | 26 | `uv run pytest examples/ch16-future-scalable-evolving/hybrid-agent/tests` |
| [`ch17-ethics-alignment-sustainability/`](./ch17-ethics-alignment-sustainability/) | 17 — Ethics, Alignment, Sustainability | `AgenticMedicalImagingHelper` | 167 | `uv run pytest examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/tests` |

**Total: 942 tests**, all passing with no API keys set (2026-07-31).

## Getting started

```bash
uv sync --all-extras --dev                                  # one root-level dependency set
uv run pytest examples/ch04-agentic-shift/research-loop/tests -q   # one example (see note below)
uv run python examples/ch04-agentic-shift/research-loop/src/main.py
./scripts/smoke.sh < /dev/null                              # every entry point, keyless
uv run pytest examples/<ch>/<example>/tests -m live         # live — needs real keys in a local .env
```

The smoke run needs stdin closed (`< /dev/null`) when started from an interactive terminal; see
the root [README](../README.md#quick-start).

> **Run pytest one example at a time.** A repo-wide `uv run pytest` fails collection: examples are
> import-isolated, so top-level module names (`llm.py`, `trace.py`, …) repeat across them and clash
> in a single process. CI loops one pytest process per example, and so should you.

## Conventions

- Every example folder has its own `README.md` with what it demonstrates, how to run it offline
  and live, and how to test it.
- Theory chapters (3, 10) keep their pattern-dictionary READMEs **and** ship a runnable sampler,
  mirroring the TypeScript original. Chapter 9 (`kaiban-distributed`) is excluded outright — see its
  README for why.
- Tests live under each example's own `tests/` directory. Every LLM/API touchpoint has a
  deterministic offline fallback so the suites stay green with zero API keys set; the `live`
  pytest marker is excluded by default (`addopts = -m "not live"` in the root `pyproject.toml`).
- Cross-chapter composition is shown by vendoring, not importing — Chapter 7's loop vendors a
  byte-identical copy of Chapter 6's `experience-buffer` into its own `src/buffer.py` (verified
  identical, not merely intended to be), matching the TypeScript original's approach, so each
  example stays self-contained.
- A module named `types.py` is impossible here: each example puts its own `src/` on `sys.path`, and
  the stdlib `types` module is already imported before user code runs, so `from types import X`
  would silently resolve to the standard library. Ports that needed one use a qualified name
  instead (`a2a_types.py`, `agent_types.py`, `ingestion_types.py`, `state.py`).

## License

MIT — see [LICENSE](../LICENSE). Sub-projects that carry their own LICENSE file override this one
for code in that folder (none currently do).
