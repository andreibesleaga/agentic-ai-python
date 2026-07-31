# Multi-Agent ETL (Python) — Product Design

> Companion document for **Chapter 8 §8.6–§8.7** of *Agentic AI Architectures: Multi-Agent System Patterns with TypeScript*, Python port. The project's [`README.md`](../README.md) carries the module layout, the agent table, the run/test instructions and the "Simplifications vs the TypeScript version" section; this document is the unified product view.

## 1. Summary

A four-agent ETL pipeline — a document extractor, a spreadsheet analyst, a normalizer and a compliance auditor — moving work items across a Kanban board with an explicit Human-in-the-Loop gate before the ERP load. The TypeScript original orchestrates this on **KaibanJS**. Python has no equivalent library, so this port ships a **minimal from-scratch Kanban framework** in `src/kanban.py` (~150 LOC) and runs the identical pipeline on top of it. Owning the framework is the point: instead of describing a library's state machine, the reader can read it.

The whole example runs offline, keyless and deterministically by default: `src/llm.py` falls back to a fixture-parsing stand-in when no `OPENAI_API_KEY` is present. Zero new dependencies — it reuses the `openai` package already in the repo root `pyproject.toml`.

## 2. PRD — Product Requirements

- **Audience.** A reader of Chapter 8 who wants to see the Kanban orchestration pattern in idiomatic Python, and a developer who wants a copy-pasteable board skeleton to build a governable agentic pipeline on.
- **Problem.** Multi-agent execution becomes opaque fast; debugging which agent stalled, which task is blocked, and which step needs human approval requires a shared state machine and a visible board. Reaching for a framework hides exactly the mechanism the chapter is about.
- **Goals.** (a) one shared state machine across four agents, small enough to read in one sitting; (b) a HITL approval gate before the high-stakes side effect; (c) explicit task contracts (description in → text out) between agents, with KaibanJS' `{taskResult:taskN}` result-passing syntax preserved; (d) one demo that runs end to end with no API key, no network and no Docker; (e) a loud, non-zero exit when the pipeline produces no payload.
- **Non-goals.** A hardened production ETL connector; a reimplementation of KaibanJS (no scheduler, concurrency, persistence, retries or telemetry); a visual board; PDF/XLSX parsing.
- **Acceptance criteria.** (a) `uv run python src/main.py` runs all four tasks and exits `0` with no key set; (b) the HITL checkpoint blocks the ERP-load task until `validate_task()` is called; (c) the audited payload's grand total equals the sum of its line items; (d) an empty payload exits non-zero; (e) the offline test suite is fully deterministic — no network, no wall clock, no randomness.

## 3. SPEC — Functional & Non-Functional

**Functional**

- `src/kanban.py` — the framework. `TaskStatus` (`TODO / DOING / AWAITING_VALIDATION / VALIDATED / DONE`), `WorkflowStatus` (`RUNNING / BLOCKED / FINISHED / ERRORED`), `Tool`, `Agent(...).work(task, context) -> str`, `Task(id, title, description, expected_output, agent, external_validation_required)`, `Team(name, agents, tasks)` with `start()`, `get_tasks_by_status()`, `validate_task()`, `on_workflow_status_change()` and `render_board()`, plus `interpolate_task_results()`.
- `src/llm.py` — the LLM seam: `LlmRequest`, the `Llm` protocol, `OpenAiLlm` (live, via the `openai` SDK), `FixtureLlm` (the deterministic fixture-parsing stand-in, one small parser per task id) and `make_llm(fallback, api_key)`.
- `src/tools.py` — `invoice_tool()` and `pricing_tool()`, two plain functions returning the text of the committed fixtures.
- `src/pipeline.py` — `build_team()` (the four agents and four tasks, verbatim from the TypeScript original) and `attach_auto_approval()` (the HITL listener).
- `src/main.py` — the entry point: read the environment once, build, run, print the board, and pick the exit code via `exit_code_for()`.
- `samples/invoice.txt` and `samples/historical_pricing.csv` — the fixtures, carrying the exact data the TypeScript example's `generate_samples.js` writes into `batch_001.pdf` and `historical_pricing.xlsx`.

**Non-functional**

- KaibanJS' state names are preserved exactly, because the chapter's prose refers to them. `TaskStatus` is a `StrEnum`, so `get_tasks_by_status('AWAITING_VALIDATION')` reads identically in both languages.
- `kanban.py` is a pure core: no I/O, no network, no environment reads, no clock. The model and the data sources are collaborators injected by constructor. That is what makes the keyless-offline invariant testable.
- Offline determinism is a hard requirement: no randomness, no wall clock, no network in any code path.
- Python ≥ 3.11; zero new dependencies beyond the root `openai`.

**Out-of-scope**

- Persistent board state across runs; multi-team coordination; concurrent task execution; production-grade retry policies; the hosted-playground variant.

## 4. User Stories

1. *As a reader of Chapter 8, I want to read the whole state machine so that the Kanban pattern stops being a library feature and becomes a mechanism I understand.*
   - Given `src/kanban.py`, when I read `Team.start()` and `Team._advance()`, then the entire lifecycle of a card is visible in two short functions with no indirection.

2. *As an operator, I want a board so that I can see which agent is stalled.*
   - Given the pipeline has run, when I call `render_board()`, then every task appears as a card in exactly one of the five columns, alongside the workflow status.

3. *As an operator, I want a HITL approval before the ERP write so that automation never commits unverified data.*
   - Given the final task sets `external_validation_required=True`, when it completes, then the workflow goes `BLOCKED` and the card sits in `AWAITING_VALIDATION`; the board does not advance until `validate_task(id)` is called.

4. *As an operator, I want agents to pass results explicitly so that a broken wiring is visible in the prompt rather than silent.*
   - Given a description containing `{taskResult:task1}`, when task 1 is `DONE`, then its result is substituted before the agent runs; when no such task exists, the placeholder is left in place rather than blanked.

5. *As a CI owner, I want a failed pipeline to fail the build.*
   - Given a run that produces an empty payload or never reaches `FINISHED`, when the process exits, then the exit code is non-zero and the reason is printed to stderr.

6. *As a developer without an API key, I want to run the demo anyway.*
   - Given no `OPENAI_API_KEY`, when I run `src/main.py`, then all four agents answer from the deterministic fixture parser, the reconciliation passes, and the process exits `0`.

## 5. Architecture

```
                 main.py  (reads env once, prints, chooses the exit code)
                    │
        ┌───────────┴────────────┐
        ▼                        ▼
   pipeline.py              llm.py  ── OpenAiLlm ──▶ OpenAI  (live only)
   4 agents, 4 tasks,         seam  └─ FixtureLlm  (deterministic, offline)
   HITL listener                 ▲
        │                        │ injected
        ▼                        │
    kanban.py  ─────────────────┘         tools.py ──▶ samples/*.txt|csv
    PURE CORE: TaskStatus, WorkflowStatus,
    Tool, Agent, Task, Team.start()
```

One direction of dependency: `kanban.py` knows nothing about OpenAI, the filesystem or the environment — it receives an `Llm` and a list of `Tool`s. `main.py` is the only module that reads `os.environ` or constructs a path. Effects live at the edges; the state machine is pure and synchronous.

**Runtime — the pipeline and its HITL gate.**

```
task1 Extraction Alpha  ──▶ invoice.txt              ──▶ text summary
task2 Extraction Beta   ──▶ historical_pricing.csv   ──▶ approved price list
task3 Transform Delta   ──▶ {taskResult:task1} + {taskResult:task2} ──▶ reconciled JSON
task4 QA Gamma          ──▶ {taskResult:task3}       ──▶ audited payload
                              │
                              └─ external_validation_required
                                 workflow BLOCKED ──▶ listener ──▶ validate_task()
                                 ──▶ VALIDATED ──▶ DONE ──▶ FINISHED
```

## 6. Implementation Map

| Chapter primitive (§) | Implementation |
|------------------------|-----------------|
| Kanban state machine (§8.2) | `TaskStatus` / `WorkflowStatus` enums + `Team._advance()` in `src/kanban.py` |
| Agent / Task / Team (§8.1) | `Agent`, `Task`, `Team` dataclasses/classes in `src/kanban.py`, wired in `src/pipeline.py` |
| Result passing | `interpolate_task_results()` — KaibanJS' `{taskResult:taskN}` syntax, unchanged |
| Human-in-the-Loop gate (§8.5) | `external_validation_required` → `BLOCKED` → `on_workflow_status_change` → `validate_task()` |
| Tool integration (§8.3) | `src/tools.py` — two plain functions replacing `PdfSearch` + `Firecrawl` |
| Visual board | `Team.render_board()` — fixed-width ASCII columns |
| Sample assets | `samples/invoice.txt`, `samples/historical_pricing.csv` |

## 7. Summary

The pipeline is intentionally small but visible: every step is a card moving across columns; every blocked card is human-actionable. The Python port's distinctive contribution is that the board itself is readable source rather than a dependency — the reader sees exactly which transition the HITL gate interrupts and exactly where a result is substituted into a prompt. Ch9 (`kaiban-distributed`) scales this pattern across actor processes; Ch15 (`compliance-proxy`) is the production-grade alternative when board visibility is not governance enough.

The trade the TypeScript version makes is type rigour for pattern clarity (`@ts-nocheck` against KaibanJS' loose types). Owning the framework lets this port keep both.

## 8. References

- Manuscript: Ch8 §8.1 (architectural foundations), §8.2 (state machine), §8.5 (HITL), §8.6–§8.7 (this hands-on).
- TypeScript original: `agentic-ai-architectures/examples/ch08-kanban-pattern/multi-agent-etl` — `src/index.ts`, `playground_code.js`, `samples/generate_samples.js`, `tests/etl.test.ts`.
- Code: `src/kanban.py` (framework), `src/pipeline.py` (the demo), `src/llm.py` (the seam), `samples/`.
- Cross-chapter: Ch3 §3.3.4 (multi-agent collaboration), Ch9 (distributed scaling), Ch10 (team archetypes), Ch15 (governance proxy).
