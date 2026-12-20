# AgenticMedicalImagingHelper

Chapter 17 — [`Ethics, Alignment, Sustainability`](../../ch17-ethics-alignment-sustainability/) ·
Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper).

Stack: **langgraph** (the fan-out / fan-in `StateGraph`), **google-genai**
(vision, with Google Search grounding), **Pillow** (resize / encode), **argparse** (CLI) — all
already root dependencies.

> ⚠️ **DISCLAIMER**: This tool is for **educational and informational purposes only**. It is
> **NOT a medical device**, **NOT a diagnostic device**, and **NOT a substitute for professional
> medical diagnosis or treatment**. All findings must be reviewed by a qualified healthcare
> professional before any clinical decision is made. Nothing it produces is auto-actioned: every
> output is a plain file, and every one of those files repeats this notice.

It is research and teaching software with no intended medical purpose and is not a medical device. In live mode, images and notes are sent to the model provider (Google Gemini or the configured provider): never use real patient data.

## Product design

See [`docs/PRODUCT.md`](./docs/PRODUCT.md) for the unified PRD / SPEC / user stories / architecture.

## What it demonstrates

A clean-architecture agentic pipeline whose orchestration layer is a LangGraph `StateGraph`, and
whose governance posture is the point of the chapter.

**The graph** — `Send` fan-out over every image, an append reducer as the fan-in:

```
                    ┌──────────────────────────────┐
   input/ ─────────▶│ scan_input_directory (infra) │
                    └──────────────┬───────────────┘
                                   │  list[SeriesInfo]
                    ┌──────────────▼───────────────┐
                    │ START                        │
                    │  conditional edge →          │
                    │  [Send("analyze_image", …)]  │   one Send per image
                    └──┬────────┬────────┬─────────┘
                       │        │        │             parallel branches,
                  ┌────▼──┐ ┌───▼───┐ ┌──▼────┐        capped by
                  │ img 1 │ │ img 2 │ │ img N │        max_concurrency
                  └────┬──┘ └───┬───┘ └──┬────┘
                       │        │        │
                       └────────┼────────┘
                                │  image_results: Annotated[list, operator.add]
                    ┌───────────▼──────────────┐
                    │ aggregate_series         │        group by series,
                    │  (fan-in, 1 call/series) │        inject context.txt
                    └───────────┬──────────────┘
                    ┌───────────▼──────────────┐
                    │ analyze_evolution        │        Improving / Stable /
                    │  (temporal comparison)   │        Worsening / Inconclusive
                    └───────────┬──────────────┘
                                ▼
                    write_reports (infra) ──▶ output/
```

**The ethics work**, all of it inspectable in code:

| Control | Where |
| --- | --- |
| Mandatory disclaimer on every output type | `src/domain/types.py` — `DISCLAIMER` is the dataclass *default*, so an output without one cannot be constructed |
| Allocative-harm probe (§17.2.2) | `src/domain/fairness.py` — 16 demographic tokens × 6 diagnostic justifiers × a 200-character window |
| Fairness regression, mocked | `tests/test_e2e_fairness.py` — probe self-test + a demographic-skewed input run |
| Fairness regression, live | `tests/live/test_smoke.py` — the same probe over real Gemini output |
| Prompt-injection / cost control | context files truncated to `MAX_CONTEXT_LENGTH = 2000` before any prompt |
| Payload control | images downscaled to fit 1024×1024 before submission (never enlarged) |
| Path-traversal protection | `src/infrastructure/file_scanner.py` |
| Failure as data | a bad image becomes `status="error"` with its disclaimer intact — it never aborts the series |

The EU AI Act / NIST AI RMF cross-walk (`docs/COMPLIANCE.md`), the threat model, and the four ADRs
— including **ADR-004**, which names seven trigger conditions for migrating off single-model
Gemini (§17.2.3 monoculture defence) — live in the TypeScript original and are not duplicated here.
This port reproduces the *code* those documents describe.

## Module layout

```
src/
├── domain/                    # innermost ring: pure data + pure functions, zero I/O
│   ├── types.py               #   entities, DISCLAIMER, MAX_CONTEXT_LENGTH, extensions
│   ├── ports.py               #   the GeminiClient Protocol the outer rings implement
│   ├── errors.py              #   MissingApiKeyError / FileScanError / ImageAnalysisError
│   └── fairness.py            #   the §17.2.2 allocative-harm probe
├── application/               # use cases over the injected port — no framework, no I/O
│   ├── analyze_image.py
│   ├── aggregate_series.py
│   └── analyze_evolution.py
├── infrastructure/            # everything that touches disk, network or env
│   ├── file_scanner.py
│   ├── gemini_client.py       #   VisionModel seam + GeminiAnalysisClient + prompts + parsers
│   └── report_writer.py       #   JSON + Markdown, snake_case → camelCase at the boundary
├── adapters/
│   └── langgraph_agent.py     # outermost ring: the StateGraph, Send fan-out, append reducer
├── run_analyze.py             # the `analyze` command: exit codes, stdout/stderr, wiring
└── main.py                    # composition root: argparse, env read once, model built once
tests/
├── conftest.py                # the per-example sys.path shim
├── fakes.py                   # ScriptedVisionModel / FakeGeminiClient / PNG factory / builders
├── test_domain_errors.py      # ← tests/unit/domain/errors.test.ts
├── test_file_scanner.py       # ← tests/unit/infrastructure/file-scanner.test.ts
├── test_report_writer.py      # ← tests/unit/infrastructure/report-writer.test.ts
├── test_gemini_client.py      # ← tests/unit/infrastructure/gemini-client.test.ts
├── test_aggregate_series.py   # ← tests/unit/application/aggregate-series.test.ts
├── test_analyze_evolution.py  # ← tests/unit/application/analyze-evolution.test.ts
├── test_langgraph_agent.py    # ← tests/unit/adapters/langgraph-agent.test.ts
├── test_e2e_full_analysis.py  # ← tests/e2e/full-analysis.test.ts (scenarios 1,2,3,4,7,8)
├── test_e2e_fairness.py       # ← tests/e2e/fairness.test.ts
├── test_e2e_cli.py            # ← tests/e2e/cli-errors.test.ts (scenarios 5,6) + exit codes 3,4
├── test_offline_fallback.py   # Python-only: the offline-fallback invariant
├── test_architecture.py       # Python-only: the inward-only import rule, asserted with ast
├── test_disclaimers.py        # Python-only: the safety contract, pinned verbatim
└── live/test_smoke.py         # ← tests/live/cli-full.test.ts, @pytest.mark.live
```

**Dependencies point inward only.** `domain` imports nothing but `domain`. `application` imports
`domain` (including the `GeminiClient` port) and nothing else — no LangGraph, no Pillow, no
`google-genai`. `infrastructure` implements the port. `adapters` is the only package that knows
LangGraph exists.

## Input / output structure

```
input/                              output/
├── patient_context.txt             ├── series_1/
├── series_1/                       │   ├── image_001_analysis.json
│   ├── image_001.png               │   ├── image_002_analysis.json
│   ├── image_002.jpg               │   └── series_summary.md
│   └── clinical_notes.txt          ├── series_2/
├── series_2/                       │   └── …
│   └── image_001.png               ├── evolution_analysis.json
└── …                               └── combined_diagnostic_report.md
```

A series is any direct sub-directory holding at least one `.png` / `.jpg` / `.jpeg`. The first
`.txt` inside it is that series' clinical context; the first `.txt` beside the series folders is
the patient-level context. Series are compared in name order, so name them chronologically.

## Run offline

No API key needed. With none set, `make_vision_model()` returns the deterministic
`OfflineVisionModel` and the run costs nothing and calls nothing.

```bash
# zero-argument demo: generates two synthetic series, runs the whole pipeline,
# prints the report tree. Always offline, even if you do have a key.
uv run python examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/src/main.py

# the real command, against your own directory
uv run python examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/src/main.py \
  analyze ./input ./output --concurrency 3 --verbose

# only some series
uv run python examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/src/main.py \
  analyze ./input --series series_1 series_2
```

Offline reports are **fixed placeholder text**, marked as such in every section: no modality is
named, no diagnosis is offered, no confidence is claimed, and each one states that no model was
called. That is deliberate — an offline run must be unmistakable, never merely plausible.

### CLI options

```
analyze <input_dir> [output_dir]

  -s, --series ID [ID …]   Process only the named series IDs
  -c, --concurrency N      Max parallel Gemini calls (default: 5)
  -v, --verbose            Print progress to stderr
```

### Exit codes

| Code | Meaning |
| ---- | --- |
| 0 | All images analyzed successfully |
| 1 | *Unused in this port.* The TypeScript CLI returns 1 for a missing API key; here that is the offline path, which warns on stderr and continues |
| 2 | Input directory not found or unreadable |
| 3 | No image series found in the input directory |
| 4 | Partial failure — some images could not be analyzed |

## Run live (env vars)

```bash
cp examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/.env.example \
   examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/.env
# edit .env with a real GOOGLE_API_KEY
uv run python examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/src/main.py \
  analyze ./input ./output --verbose
```

- `GOOGLE_API_KEY` — required for live runs and the live test. Unset → the deterministic offline
  model, zero network calls, zero cost.
- `GEMINI_API_KEY` — alternative name for the same key, checked second.
- `GEMINI_MODEL` — default `gemini-2.5-pro`, the TypeScript original's default. The live suite
  defaults to `gemini-2.5-flash`, which has free-tier quota.
- `GEMINI_TIMEOUT_MS` — per-request Gemini timeout in milliseconds, default `120000`, as in the
  TypeScript `updates` branch.

Even with a key set, a provider failure never crashes the run and never leaks the provider's error
into a report: `FallbackVisionModel` degrades to the same canned text the keyless path produces.

## Test

```bash
uv run pytest examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/tests -q
uv run pytest examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/tests/live -m live
```

170 offline tests — no key, no network, no clock, no Docker — against the TypeScript suite's 85
on the print baseline (91 on `updates`).
Every TypeScript case is ported; the extra ones cover the Python-specific seams (the `Send`
ordering guarantee, the zero-image route, the concurrency cap, the camelCase JSON boundary, the
offline-fallback invariant, and both sides of the fairness window threshold) plus two suites with
no TypeScript counterpart: `test_architecture.py`, which asserts the inward-only import rule with
`ast`, and `test_disclaimers.py`, which pins the disclaimer text, the prompt caveats, the report
footers and the 2000-character context limit so a refactor cannot quietly soften one. Plus 6
`@pytest.mark.live` tests, excluded by default by the root config's `-m "not live"`.

`mypy src` is clean; `ruff check` is clean including `C901`, `B`, `SIM` and `RET`.

Image fixtures are tiny PNGs generated by Pillow at test time (`fakes.write_png`, a few hundred
bytes each) — no binaries in the repo. All reports are written under pytest's `tmp_path`.

## Simplifications vs the TypeScript version

- **The fan-out is a real `Send`, not a `Promise.all` inside one node.** The TypeScript
  `analyzeImages` node gathers every image, runs them through `p-limit`, and returns one array;
  LangGraph Python has a first-class map-reduce primitive, and this port uses it. So there
  are four graph steps rather than three: a conditional edge from `START` emitting one
  `Send("analyze_image", task)` per image, then the `analyze_image` node itself. The fan-in is the
  `operator.add` reducer on `image_results`, and `p-limit`'s role is played by LangGraph's
  `max_concurrency` config. Verified behaviour-identical on the two properties that matter:
  branch writes land in task order (so report ordering is deterministic, as `Promise.all` gave the
  original for free), and every branch completes before `aggregate_series` runs.
- **An empty image set routes straight to `aggregate_series`.** An empty `Send` list would end the
  graph, skipping aggregation and evolution; the TypeScript version reaches both. One `or`
  expression in the fan-out restores it, and `test_no_images_still_reaches_aggregation_and_evolution`
  pins it.
- **The state schema is smaller.** `reportPaths` and `error` are declared as LangGraph channels in
  the TypeScript `Annotation.Root` but no node ever writes them (reports are written after the graph
  returns), so they are not channels here — the plan asks for a minimal schema with list-append
  reducers only. Both fields still exist on the domain `GraphState`.
- **The `GeminiClient` interface moved from `infrastructure/` to `domain/ports.py`.** TypeScript can
  declare the interface next to its implementation and `import type` it inward for free, because the
  import is erased. In Python an import is real, so leaving it there would make `application` depend
  on `infrastructure` at runtime — pulling Pillow and `google-genai` into a layer that must not know
  they exist. Same interface, same methods, one ring further in.
- **An offline mode the TypeScript original does not have.** There, a missing key exits 1 and the
  tool refuses to run. Here the repo-wide offline-fallback invariant applies: no key →
  `OfflineVisionModel`; key present but the call raises → the *same* deterministic output, via
  `FallbackVisionModel`. Consequence: exit code 1 is unused, and TypeScript's scenario 5
  ("missing API key → exit 1, no output files") becomes "runs offline, warns on stderr, exits 0".
  The canned text is written to be obviously non-clinical, and `test_offline_fallback.py` asserts
  that: no modality, no diagnosis, no confidence, the disclaimer present, and every section saying
  no model was called.
- **`prepare_image_for_gemini` returns raw bytes, not base64.** `sharp` → `toString("base64")` →
  `inlineData`; Pillow → `BytesIO` → `types.Part.from_bytes`, which base64-encodes internally.
  Same 1024×1024 fit-inside, never-enlarge resize, same PNG re-encode.
- **`google-genai`, not `@google/generative-ai`.** The current SDK. Google Search grounding is
  configured as `types.Tool(google_search=types.GoogleSearch())` instead of the TypeScript
  version's `as any` cast, so the ADR-002 grounding behaviour is preserved without the escape hatch.
- **Timestamps come from an injected clock.** `GeminiAnalysisClient(model, now=…)` defaults to a
  UTC ISO clock formatted exactly like JavaScript's `toISOString()`; tests pass a fixed one, so no
  assertion in this project depends on the wall clock.
- **The zod schemas are dropped.** `AbnormalitySchema` / `ParsedImageResponseSchema` are exported
  from the TypeScript `domain/types.ts` but never used — no code path validates against them. The
  `Abnormality` and `TrendItem` shapes they describe are ported as dataclasses; the unused runtime
  validators are not.
- **One dead path-traversal check is dropped.** The TypeScript scanner has two: a per-series check
  (ported) and a `path.normalize(resolved) !== resolved` check on the input root, which can never
  be true for an already-resolved path. Only the live one is kept.
- **The scanner sorts directory entries.** `fs.readdir` order is unspecified; `sorted(iterdir())`
  makes series order deterministic across runs and filesystems, which the golden-ish report
  assertions rely on.
- **JSON keys are camelCased at the boundary.** Python fields are `snake_case`; the report writer
  translates on the way out, so `image_001_analysis.json` is key-compatible with the TypeScript
  original's. Field *order* differs slightly: Python dataclasses require defaulted fields last, so
  `processedAt` moves up and the optional fields follow.
- **`extract_findings` strips indented bullets properly.** The TypeScript version filters on the
  trimmed line but strips the dash from the untrimmed one, so an indented `  - foo` survives as
  `- foo`. No test depends on the quirk and Gemini does not emit indented bullets in that section;
  the port just strips them.
- **Synchronous throughout.** The TypeScript pipeline is `async`; LangGraph Python runs sync nodes
  in a thread pool for parallel branches, so the fan-out is genuinely concurrent without an
  `asyncio` layer. The `google-genai` client used here is the synchronous one. So the TypeScript
  `withTimeout` (a `Promise.race`, on `updates`) becomes `with_timeout`, which waits on a one-worker
  thread for `GEMINI_TIMEOUT_MS`. It wraps the one transport call all three operations share, and a
  timeout degrades to the offline text through `FallbackVisionModel`, like any provider failure.
- **A zero-argument demo mode.** `main.py` with no arguments generates two synthetic series in a
  temp workspace and runs the pipeline offline, so the example satisfies the repo's
  "runs keyless, exits 0" rule without needing an `input/` directory checked in. It is *always*
  offline, even with a key present — a bare `main.py` should not be able to spend money or emit
  medical-looking text from a real model.
- **`docs/` is one file.** The TypeScript project carries `PRD.md`, `SPEC.md`, `COMPLIANCE.md`,
  `PLAN.md`, `SECURITY_CHECKLIST.md`, `BOOTSTRAP_MISSION.md`, a threat model and four ADRs. This
  port carries `docs/PRODUCT.md` (the repo-wide convention) and points at the originals; they are
  documents about the system, not code, and duplicating them would let them drift.
- **Docker, `docker-compose.yml` and the ESLint/Prettier/Jest config are not ported** — the Python
  repo has one root `pyproject.toml`, and running the CLI needs no container.

## Cross-chapter ties

| Chapter | Connection |
| --- | --- |
| Ch 3 §3.3.4 / Ch 9 | Fan-out / fan-in is the pattern this graph is built from. |
| Ch 14 `observable-agent` | Where this project's cost and latency would be instrumented. |
| Ch 15 `compliance-proxy` | Runtime policy enforcement; this project documents its posture, that one enforces it. |
| Ch 17 §17.2.3 | Single-model monoculture risk — ADR-004 in the TypeScript original. |

## License

MIT — see the repository root `LICENSE`. The TypeScript original is distributed under GPL v3; this Python port is relicensed MIT by the
sole copyright holder, Andrei N. Besleaga.
