# Multi-Agent ETL

Chapter 8 — [`The Kanban Pattern`](../../ch08-kanban-pattern/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch08-kanban-pattern/multi-agent-etl`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch08-kanban-pattern/multi-agent-etl).

A four-agent ETL pipeline — PDF extractor, spreadsheet analyst, normalizer, compliance
auditor — moving work items across a Kanban board, with a Human-in-the-Loop gate before the
ERP load. The TypeScript original runs on **KaibanJS**; Python has no equivalent library, so
this port ships a **minimal from-scratch Kanban framework** (`src/kanban.py`, ~150 lines of
code) and runs the same pipeline on top of it. That framework *is* the teaching artifact.

## What it demonstrates

- **Five task states and four workflow states**, with KaibanJS' exact names, because the
  chapter's prose refers to them:
  `TODO → DOING → AWAITING_VALIDATION → VALIDATED → DONE` and
  `RUNNING / BLOCKED / FINISHED / ERRORED`.
- **`{taskResult:taskN}` interpolation** — KaibanJS' result-passing syntax, kept verbatim: a
  task's description quotes the output of earlier tasks, resolved just before its agent runs.
- **The HITL gate.** The last task sets `external_validation_required=True`. When it finishes,
  its card parks in `AWAITING_VALIDATION`, the whole workflow goes `BLOCKED`, the
  `on_workflow_status_change` listener fires, finds the card via
  `get_tasks_by_status('AWAITING_VALIDATION')`, and `validate_task(id)` resumes the board.
- **One readable state machine.** `Team.start()` is a single loop you can follow top to
  bottom; there is no scheduler, no plugin system, no async.
- **An ASCII board** (`render_board()`) standing in for KaibanJS' visual board.
- **Failing loudly.** The final payload is the last task's result; an empty payload exits
  non-zero, exactly as the TypeScript original sets `process.exitCode = 1`.

```
Enterprise Document Processing Pipeline [FINISHED]
+---------------------+---------------------+---------------------+---------------------+---------------------+
| TODO                | DOING               | AWAITING_VALIDATION | VALIDATED           | DONE                |
+---------------------+---------------------+---------------------+---------------------+---------------------+
|                     |                     |                     |                     | PDF Invoice Extr... |
|                     |                     |                     |                     | XLS Procurement ... |
|                     |                     |                     |                     | Data Normalizati... |
|                     |                     |                     |                     | Compliance Revie... |
+---------------------+---------------------+---------------------+---------------------+---------------------+
```

## Honest note about offline mode

**The offline fake demonstrates board mechanics, not LLM extraction quality.** With no API key
set, `FixtureLlm` in `src/llm.py` answers every agent by *parsing the fixture out of the prompt
with a regular expression* and emitting the shape that task expects. It is a deterministic
stand-in, not a model, and it says nothing about how well a real LLM would read an invoice.
What the offline run does faithfully demonstrate — and what the tests assert — is the Kanban
machinery: the state transitions, the result passing, the HITL block/approve/resume cycle, the
reconciliation check, and the non-zero exit on an empty payload. Set `OPENAI_API_KEY` to see
the identical pipeline driven by real extraction.

## Product design

See [`docs/PRODUCT.md`](./docs/PRODUCT.md) for the unified PRD / SPEC / user stories /
architecture.

## Module layout

```
src/
├── kanban.py     # THE FRAMEWORK: TaskStatus, WorkflowStatus, Tool, Agent, Task, Team.
│                 # Pure core - no I/O, no network, no env, no clock.
├── llm.py        # the LLM seam: OpenAiLlm (live) | FixtureLlm (deterministic) | make_llm()
├── tools.py      # the two data sources, as plain tool functions over samples/
├── pipeline.py   # the ETL demo: 4 agents, 4 tasks, 1 team, the HITL auto-approval
└── main.py       # thin entry point: read env, build, run, print the board, choose the exit code
samples/
├── invoice.txt              # the text content of the TS example's batch_001.pdf
└── historical_pricing.csv   # the rows of its historical_pricing.xlsx
tests/
├── conftest.py       # puts src/ on sys.path for import-without-install
├── test_kanban.py    # the framework's state machine, tested directly, no LLM at all
├── test_etl.py       # the end-to-end run, the reconciliation, the empty-payload exit path
└── live/test_smoke.py  # @pytest.mark.live — one real run, excluded by default
```

The four agents and their models are the TypeScript original's, unchanged:

| Agent | Role | Model |
| ----- | ---- | ----- |
| Extraction Alpha | Senior Document Parsing Specialist | `gpt-4o-mini` |
| Extraction Beta | Tabular Data Analyst | `gpt-4o-mini` |
| Transform Delta | Data Normalization Engineer | `gpt-4o` |
| QA Gamma | Financial Compliance Auditor | `gpt-4o` |

## Run offline

```bash
uv run python examples/ch08-kanban-pattern/multi-agent-etl/src/main.py
```

No API key, no network, no arguments. Prints the HITL notice, the finished board and the
audited JSON payload, and exits `0`.

## Run live (env vars)

```bash
cp examples/ch08-kanban-pattern/multi-agent-etl/.env.example examples/ch08-kanban-pattern/multi-agent-etl/.env
# edit it and set OPENAI_API_KEY, then:
OPENAI_API_KEY=sk-... uv run python examples/ch08-kanban-pattern/multi-agent-etl/src/main.py
```

| Variable | Default | Meaning |
| -------- | ------- | ------- |
| `OPENAI_API_KEY` / `VITE_OPENAI_API_KEY` | *(unset)* | Set → real OpenAI calls. Unset → the deterministic fake. |
| `OPENAI_MODEL_EXTRACTION` | `gpt-4o-mini` | Model for Extraction Alpha and Beta. |
| `OPENAI_MODEL_REASONING` | `gpt-4o` | Model for Transform Delta and QA Gamma. |

The offline-fallback invariant holds in live mode too: if a real call raises (bad key, rate
limit, outage), `OpenAiLlm` returns the deterministic fake's answer for that task rather than
crashing the board or leaking the provider error.

## Test

```bash
uv run pytest examples/ch08-kanban-pattern/multi-agent-etl/tests -q          # offline, keyless
OPENAI_API_KEY=sk-... uv run pytest -m live \
    examples/ch08-kanban-pattern/multi-agent-etl/tests/live -q               # live smoke
```

`test_kanban.py` tests the framework with no LLM involved at all: initial `TODO` status (the
port of the TypeScript `etl.test.ts` case), interpolation, the full status sequence
`RUNNING → BLOCKED → RUNNING → FINISHED`, blocking, resuming both via a restart and from
inside the `BLOCKED` callback, `ERRORED` on an agent failure, and board rendering.
`test_etl.py` runs the real pipeline against the fixtures and asserts the reconciliation
(grand total == sum of the line items) plus every non-zero-exit path.

## Simplifications vs the TypeScript version

- **KaibanJS is not ported.** `src/kanban.py` is a purpose-built ~150-LOC framework
  reproducing only the behaviour the chapter describes: the five task states, the four
  workflow states, `{taskResult:taskN}` interpolation, `external_validation_required`, the
  status-change hook and a board renderer. It has no scheduler, no concurrency, no
  persistence, no retries, no telemetry, and no plugin surface. Anything KaibanJS does beyond
  that is out of scope by design.
- **Sequential, synchronous execution.** KaibanJS may run independent tasks concurrently;
  `Team.start()` runs the four tasks strictly in list order. Nothing in this pipeline is
  parallel (task 3 needs both extractions), so the observable behaviour is identical and the
  code is one loop instead of a scheduler. Nothing here is `async`.
- **Data sources are local fixtures, not HTTP fetches.** The TypeScript version wires
  KaibanJS' `PdfSearch` (over `batch_001.pdf`) and `Firecrawl` (over `historical_pricing.xlsx`),
  both of which fetch from a GitHub-raw URL. This port reads `samples/invoice.txt` (the text
  content of that PDF) and `samples/historical_pricing.csv` (the rows of that spreadsheet)
  through two plain tool functions. Consequences: no `FIRECRAWL_API_KEY`, no
  `INVOICE_PDF_PATH` / `PRICING_XLS_URL`, no PDF or XLSX parsing dependency, and no network in
  any code path.
- **Two task prompts differ slightly**, because of the above: task 1 says "the provided
  invoice document" instead of "the provided PDF file", and task 2 says "the tabular pricing
  records" instead of interpolating a spreadsheet URL. Every other prompt, title,
  `expected_output`, agent name, role, goal and background is verbatim from `src/index.ts`.
- **The HITL auto-approval is inline, not on a timer.** The TypeScript script approves from a
  3-second `setTimeout` "to demonstrate moving forward"; this port approves inside the
  `BLOCKED` callback. Same board transitions, no wall clock — which is what keeps the
  end-to-end test deterministic.
- **The offline fake is not a model.** See the honest note above: it regex-parses the fixtures
  so the reconciliation assertion is deterministic. It demonstrates board mechanics, not
  extraction quality.
- **One provider, no Anthropic branch.** All four agents are OpenAI, exactly as the TypeScript
  original configures them; the TS file's comment about `llmInstance` and Claude's
  `temperature`/`top_p` pairing is a KaibanJS-specific workaround with nothing to port.
- **No playground variant.** The TypeScript example has two entry points (`playground_code.js`
  for the hosted KaibanJS playground and `src/index.ts` for the CLI); there is no Python
  playground, so this port has the single `src/main.py`.
- **No visual board.** `render_board()` prints fixed-width ASCII columns; long task titles are
  truncated to the column width. It is a faithful view of the state, not of KaibanJS' UI.
- **`@ts-nocheck` has no analogue.** The TypeScript file opts out of type checking because
  KaibanJS' published types are loose. Owning the framework means this port is fully typed
  instead — which is, incidentally, the clearest argument the chapter makes for understanding
  the pattern rather than the library.

## License

MIT — see [LICENSE](../../../LICENSE).
