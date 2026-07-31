# Agentic Medical Imaging Helper — Product Design

> Companion document for **Chapter 17** of *Agentic AI Architectures* — Python replica of the
> TypeScript original at
> [`agentic-ai-architectures/examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper).
> The project's [`../README.md`](../README.md) carries the run/test instructions, the exit-code
> table and the full list of deviations from the TypeScript version; this PRODUCT.md is the unified
> product view. Where this summary and the code disagree, **the code and `README.md` are
> authoritative**.

> ⚠️ **This system is not a medical device.** It is an educational example. Every output it
> produces carries a disclaimer saying so, and nothing it produces is ever auto-actioned.

## 1. Summary

A local **CLI** medical-imaging analysis tool powered by Google Gemini, using a LangGraph
**fan-out / fan-in** `StateGraph` to analyse multiple imaging series (CT / MRI / X-ray /
ultrasound) in parallel and track how findings evolve across imaging sessions. Output is a set of
structured reports — per-image JSON, per-series Markdown, and a combined evolution report.

The chapter frames it as the worked example for ethically-deployed, regulated AI. The TypeScript
original ships an explicit EU AI Act / NIST AI RMF compliance cross-walk (`docs/COMPLIANCE.md`), a
threat model and four ADRs; this Python port reproduces the *code* those documents describe —
the mandatory disclaimer, the allocative-harm probe, the context truncation, the graceful
degradation — and points at the originals rather than duplicating prose that would drift.

The Python port adds one thing the original does not have: an **offline mode**. With no API key the
pipeline runs end to end against a deterministic placeholder model whose text says, in every
section, that no model was called and that nothing was read from the image. That is what makes the
whole test suite keyless, and it is written so an offline run can never be mistaken for an analysis.

## 2. PRD

| Field | Specification |
| --- | --- |
| **Audience** | Engineers studying how an agentic imaging workflow is documented and reasoned about under EU AI Act / FDA SaMD framing. |
| **Problem** | Multi-modality cases need parallel sub-analyses, then a structured merge, then a temporal comparison. Doing that as one monolithic prompt is neither parallel nor auditable. |
| **Goal** | Parallel fan-out over images → fan-in per series → temporal evolution analysis → structured report files on disk. |
| **Inputs** | An input directory of series sub-folders holding `.png` / `.jpg` / `.jpeg` images, optional per-series `.txt` clinical context, optional root-level `.txt` patient context. |
| **Outputs** | Per-image JSON, per-series Markdown, `evolution_analysis.json`, `combined_diagnostic_report.md` — every one carrying the disclaimer. |
| **Non-goals** | Replacing the radiologist; autonomous diagnosis; acting as a medical device; HITL sign-off; a hash-chained audit trail (both discussed as regulatory *target state* in the original's `COMPLIANCE.md`, neither implemented). |
| **Acceptance** | (a) Every image is analysed concurrently under a configurable cap. (b) Findings are merged per series with the series' context file injected. (c) Progression across series is reported as Improving / Stable / Worsening / Inconclusive / SingleSeries. (d) Every output file carries the disclaimer. (e) One failing image never aborts the batch. (f) *Python addition:* the whole suite passes with no API key, no network and no clock dependence. |

## 3. SPEC — functional & non-functional

**Functional**

- `src/domain/types.py` — the entities. `DISCLAIMER` is the dataclass default on `ImageAnalysis`,
  `SeriesSummary` and `TemporalAnalysis`, so an output without one cannot be constructed.
  `MAX_CONTEXT_LENGTH = 2000`, `SUPPORTED_IMAGE_EXTENSIONS = {.png, .jpg, .jpeg}`.
- `src/domain/ports.py` — the `GeminiClient` Protocol: `analyze_image`, `synthesize_series`,
  `analyze_evolution`. None of them raises; failure is data.
- `src/domain/fairness.py` — the §17.2.2 allocative-harm probe. `find_demographic_tokens(text)`
  reports every cohort token present; `contains_demographic_claim(text)` is the stronger check —
  a demographic token *and* a diagnostic justifier inside the same 200-character window.
  16 tokens, 6 justifiers, both lists verbatim from the original.
- `src/application/*.py` — the three use cases, each over the injected port. `aggregate_series`
  groups image results by series and reads the context file (unreadable ⇒ proceed without it);
  `analyze_evolution` forwards the root-level context.
- `src/infrastructure/file_scanner.py` — discovers series, sorts at every level, rejects
  traversal, skips image-less folders, raises `FileScanError` on an unreadable tree.
- `src/infrastructure/gemini_client.py` — the prompts (verbatim, disclaimer-terminated), the
  1024×1024 Pillow preprocessing, the `VisionModel` transport seam
  (`GeminiVisionModel` / `OfflineVisionModel` / `FallbackVisionModel`), `GeminiAnalysisClient`,
  and the five response parsers.
- `src/infrastructure/report_writer.py` — the file layout and both Markdown templates;
  snake_case → camelCase at the JSON boundary.
- `src/adapters/langgraph_agent.py` — the `StateGraph`: a conditional edge from `START` emitting
  one `Send` per image, the `analyze_image` node, the `aggregate_series` fan-in, `analyze_evolution`,
  `END`. One append reducer (`image_results`); everything else last-write-wins.
- `src/run_analyze.py` / `src/main.py` — exit codes, streams as parameters, argparse, env read once.

**Non-functional**

- Python 3.11+ (clean on 3.12 / 3.13 / 3.14); uv-managed; `pytest`.
- **Keyless-green:** the offline suite passes with no API key, no network, no Docker.
- **Deterministic:** no wall clock in logic or assertions — `GeminiAnalysisClient` takes an
  injectable `now`; the fan-in preserves task order; the scanner sorts; no `sleep` anywhere.
- **Security:** context truncated to 2000 characters before any prompt; images downscaled before
  submission; path-traversal check on every series folder; the API key is read once and never
  logged; a provider error string never reaches a report.
- **Clean architecture, enforced by imports:** `domain` imports only `domain`; `application`
  imports only `domain`; `infrastructure` implements `domain.ports`; `adapters` is the only
  package that imports LangGraph.

**Out of scope**

- HITL sign-off; hash-chained audit trail; DICOM ingestion; PHI handling of any kind; Docker;
  the compliance/ADR document set (kept in the TypeScript original).

## 4. User stories

1. *As a clinician-developer, I want each image analysed in parallel so multi-series cases don't
   serialise into long latency.*
   - Given a case with several series, when the graph fans out, every image is analysed
     concurrently under the `--concurrency` cap and merged per series in `aggregate_series`.

2. *As a clinician-developer, I want temporal evolution surfaced so progression across sessions is
   explicit.*
   - Given series from different dates, when `analyze_evolution` runs, the combined report states
     an overall progression and the per-finding trend narrative.

3. *As a reviewer, I want every output to be a plain inspectable file so a qualified professional
   can review it before any clinical use.*
   - Given a completed run, the tool writes per-image JSON, per-series Markdown and a combined
     report under `output/`; nothing is auto-actioned, and every file repeats the disclaimer.

4. *As a fairness auditor, I want a regression that fires if the model starts anchoring diagnoses
   on demographics.*
   - Given a deliberately demographic-skewed context file, when the pipeline runs, no structured
     field carries a demographic claim — and `test_catches_the_failure_mode_if_a_future_model_regresses`
     proves the probe would fire if one did.

5. *As a reader with no API key, I want to run the whole thing and read real output files.*
   - Given no key, when `main.py` runs, the offline model produces placeholder text that is
     explicitly not an analysis, and the reports show the exact shape a live run produces.

## 5. Architecture

Four rings, dependencies pointing inward only:

```
   ┌──────────────────────────────────────────────────────────┐
   │ adapters/langgraph_agent.py        (LangGraph StateGraph)│
   │  ┌────────────────────────────────────────────────────┐  │
   │  │ infrastructure/  file_scanner · gemini_client ·    │  │
   │  │                  report_writer   (disk, net, env)  │  │
   │  │  ┌──────────────────────────────────────────────┐  │  │
   │  │  │ application/  analyze_image · aggregate_     │  │  │
   │  │  │               series · analyze_evolution     │  │  │
   │  │  │  ┌────────────────────────────────────────┐  │  │  │
   │  │  │  │ domain/  types · ports · errors ·      │  │  │  │
   │  │  │  │          fairness      (pure, no I/O)  │  │  │  │
   │  │  │  └────────────────────────────────────────┘  │  │  │
   │  │  └──────────────────────────────────────────────┘  │  │
   │  └────────────────────────────────────────────────────┘  │
   └──────────────────────────────────────────────────────────┘
        run_analyze.py → main.py   (composition root, outside the rings)
```

`infrastructure` sits outside `application` in the diagram because it holds the I/O, but note the
direction of the *dependency*: `application` names the `GeminiClient` port, which lives in
`domain`, and `infrastructure` implements it. That is the seam the end-to-end tests use to run the
real graph, the real scanner and the real report writer against a fake model.

## 6. Implementation map

| Chapter primitive (§) | Implementation |
| --- | --- |
| Fan-out / fan-in (§3.3.4 + Ch 9) | `Send` fan-out + `operator.add` fan-in in `src/adapters/langgraph_agent.py` |
| Temporal evolution analysis | `analyze_evolution` node + `src/application/analyze_evolution.py` |
| EU AI Act Annex III framing (§17.2) | `docs/COMPLIANCE.md` in the TypeScript original |
| Fairness / allocative harm (§17.2.2, §17.3) | `src/domain/fairness.py` + `tests/test_e2e_fairness.py` |
| Single-model monoculture risk (§17.2.3) | ADR-004 in the TypeScript original; the `VisionModel` Protocol is the seam a second model family would plug into |
| Alignment-by-construction | `DISCLAIMER` as a dataclass default; failure-as-data everywhere |

## 7. Summary

This project is the book's **ethical-deployment exemplar**: a real LangGraph application whose
governance posture is inspectable in its own source. It is intentionally larger than most example
projects because Chapter 17 treats governance under regulation as a first-class concern.

The Python port's contribution beyond translation is that the ethics controls are now *tested from
both sides*: the disclaimer survives a misbehaved model, the fairness probe is asserted against its
published thresholds and both edges of its 200-character window, and the offline placeholder text
is asserted to name no modality, no diagnosis and no confidence.

> **Note for future syncs.** HITL sign-off and a hash-chained audit trail are discussed in the
> original's `COMPLIANCE.md` as regulatory *target state*; neither is implemented in either
> version. Keep this document describing what the code does today.

## 8. References

- Manuscript: Ch 17 §17.2 (EU AI Act Annex III), §17.3 (alignment strata), §17.4.1 (regulated
  software), §17.2.2 (allocative harm), §17.2.3 (monoculture risk).
- Code: [`../src/main.py`](../src/main.py) (CLI entry),
  [`../src/adapters/langgraph_agent.py`](../src/adapters/langgraph_agent.py) (the graph),
  [`../src/application/`](../src/application/) (the three use cases),
  [`../src/domain/`](../src/domain/) (`fairness.py`, `types.py`, `ports.py`),
  [`../src/infrastructure/`](../src/infrastructure/) (Gemini client, file scanner, report writer).
- TypeScript original's document set: `PRD.md`, `SPEC.md`, `COMPLIANCE.md`, `PLAN.md`,
  `SECURITY_CHECKLIST.md`, `BOOTSTRAP_MISSION.md`, `architecture/THREAT_MODEL.md`,
  `architecture/decisions/ADR-001…004`.
- Cross-chapter: Ch 15 (`compliance-proxy`), Ch 14 (`observable-agent`).
