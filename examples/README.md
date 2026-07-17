# Examples

Companion code (Python replica) for **Agentic AI Architectures: Multi-Agent System Patterns with
TypeScript** (Besleaga, 2026). Mirrors the chapter/example directory layout of the TypeScript
original, [`agentic-ai-architectures`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples),
exactly — same chapter numbers, same example names, same theory/exclusion chapters.

Each subdirectory is keyed to a book chapter. Every runnable example is self-contained (own
README, own `.env.example`, own `src/` + `tests/`). Pick the chapter you care about.

> **Status:** this is the scaffold. No implementation code exists yet — every example directory
> currently holds only a `README.md`, a `.env.example`, and empty `src/` / `tests/` placeholders.
> See `PYTHON-PHP-REPLICATION-PLAN.md` in the parent `BOOK/` directory for the phased
> implementation plan.

## Chapter index

| Directory | Chapter | Status | Offline run recipe |
|-----------|---------|--------|---------------------|
| [`ch01-landscape/`](./ch01-landscape/) | 1 — The Agentic AI Landscape | scaffold — implementation pending (3 sub-projects) | `uv run pytest examples/ch01-landscape/` |
| [`ch02-environment/`](./ch02-environment/) | 2 — Setting Up the Practitioner's Environment | scaffold — implementation pending | `uv run pytest examples/ch02-environment/agent-console` |
| [`ch03-agentic-patterns/`](./ch03-agentic-patterns/) | 3 — The Theory of Agentic Design Patterns | theory only (pattern dictionary) | n/a — README.md |
| [`ch04-agentic-shift/`](./ch04-agentic-shift/) | 4 — The Agentic Shift | scaffold — implementation pending | `uv run pytest examples/ch04-agentic-shift/research-loop` |
| [`ch05-agentic-data/`](./ch05-agentic-data/) | 5 — The Agentic Data Stack | scaffold — implementation pending | `uv run pytest examples/ch05-agentic-data/memory-data` |
| [`ch06-memory-patterns/`](./ch06-memory-patterns/) | 6 — Perception and Cognitive Memory Patterns | scaffold — implementation pending | `uv run pytest examples/ch06-memory-patterns/experience-buffer` |
| [`ch07-reasoning-decision-patterns/`](./ch07-reasoning-decision-patterns/) | 7 — Reasoning and Decision Patterns | scaffold — implementation pending | `uv run pytest examples/ch07-reasoning-decision-patterns/validation-reasoning-loop` |
| [`ch08-kanban-pattern/`](./ch08-kanban-pattern/) | 8 — The Kanban Pattern | scaffold — implementation pending | `uv run pytest examples/ch08-kanban-pattern/multi-agent-etl` |
| [`ch09-distributed-actor-model/`](./ch09-distributed-actor-model/) | 9 — The Distributed Actor Model | excluded (see README) | n/a — README.md |
| [`ch10-team-archetypes/`](./ch10-team-archetypes/) | 10 — Team Archetypes | theory only (pattern dictionary) | n/a — README.md |
| [`ch11-a2a-protocol/`](./ch11-a2a-protocol/) | 11 — Agent-to-Agent (A2A) Protocol | scaffold — implementation pending | `uv run pytest examples/ch11-a2a-protocol/concierge-vendor` |
| [`ch12-mcp-protocol/`](./ch12-mcp-protocol/) | 12 — The Model Context Protocol | scaffold — implementation pending | `uv run pytest examples/ch12-mcp-protocol/enterprise-telemetry` |
| [`ch13-advanced-agentic/`](./ch13-advanced-agentic/) | 13 — OS-Level Personal Agents | scaffold — implementation pending | `uv run pytest examples/ch13-advanced-agentic/personal-agent` |
| [`ch14-observability-testing-economics/`](./ch14-observability-testing-economics/) | 14 — Observability, Testing, Economics | scaffold — implementation pending | `uv run pytest examples/ch14-observability-testing-economics/observable-agent` |
| [`ch15-governance/`](./ch15-governance/) | 15 — Security, Governance & Compliance | scaffold — implementation pending | `uv run pytest examples/ch15-governance/compliance-proxy` |
| [`ch16-future-scalable-evolving/`](./ch16-future-scalable-evolving/) | 16 — Future: Scalable, Self-Evolving | scaffold — implementation pending | `uv run pytest examples/ch16-future-scalable-evolving/hybrid-agent` |
| [`ch17-ethics-alignment-sustainability/`](./ch17-ethics-alignment-sustainability/) | 17 — Ethics, Alignment, Sustainability | scaffold — implementation pending | `uv run pytest examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper` |

## Getting started (once implemented)

```bash
uv sync                                            # installs the single root-level dependency set
uv run pytest                                      # full offline suite, keyless, all chapters
uv run pytest examples/ch04-agentic-shift/research-loop   # one chapter
uv run pytest -m live                              # live suite — needs real keys in a local .env
```

## Conventions

- Every example folder has its own `README.md` with what it demonstrates, how to run it offline
  and live, and how to test it.
- Theory chapters (3, 10) carry a short pointer README to the TypeScript original's pattern
  dictionary rather than runnable code. Chapter 9 (`kaiban-distributed`) is excluded outright — see
  its README for why.
- Tests live under each example's own `tests/` directory. Every LLM/API touchpoint has a
  deterministic offline fallback so `uv run pytest` stays green with zero API keys set; the `live`
  pytest marker is excluded by default (`addopts = -m "not live"` in the root `pyproject.toml`).
- Cross-chapter composition is shown by vendoring, not importing — e.g. Chapter 7's loop will vendor
  a byte-identical copy of Chapter 6's `experience-buffer` into its own `src/buffer.py`, matching
  the TypeScript original's approach, so each example stays self-contained.

## License

MIT — see [LICENSE](../LICENSE). Sub-projects that carry their own LICENSE file override this one
for code in that folder (none currently do).
