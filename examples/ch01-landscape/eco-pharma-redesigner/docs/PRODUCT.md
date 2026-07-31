# Eco-Pharma Redesigner (Python) — Product Design

> Companion document for **Chapter 1** of *Agentic AI Architectures: Multi-Agent System Patterns
> with TypeScript*, Python port. Adapted from the TypeScript original's
> [`docs/PRODUCT.md`](https://github.com/andreibesleaga/agentic-ai-architectures/blob/main/examples/ch01-landscape/eco-pharma-redesigner/docs/PRODUCT.md)
> — same product, same architecture, Python stack.

## 1. Summary

A multiple-agent PoC pipeline that proposes more sustainable pharma packaging: a **vision agent**
extracts current materials + chemical constraints from a packaging image, an **ESG agent** proposes
substitute materials with sustainability scores and justifications, and a fused **auditor /
synthesizer** rejects any proposal that violates the drug's storage constraints before emitting the
final report. Built on the official `google-genai` SDK against Gemini, with pydantic-validated
structured outputs at every boundary. The Ch1 canonical example of the "linear agent pipeline"
shape — and of the *PoC Trap* the chapter warns about.

## 2. PRD — Product Requirements

- **Audience.** Pharma packaging product teams running early-stage redesign sprints; chemists who
  need an LLM-aided shortlist before lab work.
- **Problem.** Sustainability redesign requires merging visual analysis (the current packaging) with
  constraint reasoning (chemical stability, regulatory headers). One model running unstructured
  prompts produces hallucinated suggestions; chaining structured agents fixes the contract.
- **Goals.** (a) extract `currentMaterials[]` + `chemicalConstraints[]` from an image + drug-spec
  text in a single multimodal call; (b) propose alternatives carrying `material`, `reasoning` and
  `sustainabilityScore`; (c) reject constraint-violating proposals and emit an auditable
  `FinalReport`; (d) all outputs pydantic-validated.
- **Non-goals.** Replacing the chemist; lab validation; regulatory submission generation.
- **Acceptance criteria.** (a) `run_vision_agent(llm, image, specs)` returns a `VisionOutput`;
  (b) the auditor's report names every rejected material with a `rejectionReason` and exactly one
  `approvedRedesign`; (c) model output that violates a schema never reaches downstream code;
  (d) with no API key the whole pipeline still runs end-to-end off `fixtures/analysis.json`.

## 3. SPEC — Functional & Non-Functional

**Functional**

- Three callable agents in `src/pipeline.py`: `run_vision_agent(llm, image, drug_specs)`,
  `run_esg_agent(llm, context)`, `run_auditor_agent(llm, context, proposals)`.
- pydantic schemas in `src/schemas.py`: `VisionOutput`, `Proposal`/`EsgOutput`,
  `RejectedProposal`/`ApprovedRedesign`/`FinalReport` — camelCase on the wire, snake_case in Python.
- All three agents go through `src/llm.py` and call `client.models.generate_content(...)` on
  `gemini-2.5-flash-lite` with the pydantic model as Gemini's `response_schema`.
- Image input is `bytes`, sent as an inline base64 part (`types.Part.from_bytes`) in the same
  request as the prompt text.

**Non-functional**

- Type-hinted throughout; `ruff` clean; Python ≥ 3.11.
- One provider key required for the live path (`GOOGLE_API_KEY` or `GEMINI_API_KEY`); zero keys
  required for the offline path, which is the default.
- Deterministic where possible: structured-object generation rather than free-form text, and a
  fixture-replay seam with no clock and no randomness for the offline path.

**Out-of-scope**

- Multi-turn dialogue, persistent state, evaluation harness (deferred to Ch14), supplier price
  lookup, any UI.

## 4. User Stories

1. *As a packaging engineer, I want a structured list of current materials extracted from a photo so
   that I don't have to type them manually.*
   - Given a packaging image, when `run_vision_agent(llm, image, specs)` runs, the result is a
     `VisionOutput` with `current_materials: list[str]` and `chemical_constraints: list[str]`.

2. *As a packaging engineer, I want substitute materials each tied to a justification so that I can
   defend the shortlist to a chemist.*
   - Given a `VisionOutput`, when `run_esg_agent()` runs, every entry of
     `EsgOutput.proposed_alternatives` has a `material`, a `reasoning` and a 1–10
     `sustainability_score`.

3. *As a regulatory reviewer, I want the unsafe options struck out with a reason so that the
   shortlist is auditable.*
   - Given the ESG proposals and the drug constraints, when `run_auditor_agent()` runs, the
     `FinalReport` lists each `rejectedProposals[].rejectionReason` and one `approvedRedesign`.

4. *As a developer, I want schema-validated outputs so that I catch the model's mistakes at the seam.*
   - Given a model response that violates a schema, when it is validated, the failure happens at the
     seam — the pipeline degrades to the canned fixture instead of passing malformed data downstream.

## 5. Architecture

Identical shape to the TypeScript original — same three agents, same prompts, same output JSON; only
the SDK and the language idiom differ. Diagrams (context / runtime / components) live with the
TypeScript original at
[`examples/ch01-landscape/eco-pharma-redesigner/docs`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch01-landscape/eco-pharma-redesigner/docs).

```
fixtures/blister_pack.png ─┐
                           ├─> run_vision_agent  -> VisionOutput
drug spec text ────────────┘          │
                                      v
                            run_esg_agent        -> EsgOutput
                                      │
                                      v
                            run_auditor_agent    -> FinalReport (JSON to stdout)

every arrow crosses src/llm.py: GeminiLlm (key) | CannedLlm (no key, or a failed call)
```

## 6. Implementation Map

| Chapter primitive (§) | Implementation |
|------------------------|-----------------|
| Linear agent pipeline / the PoC Trap (Ch1 §1.6) | `src/pipeline.py` chains vision → ESG → auditor |
| Structured outputs (Ch5 ingestion lens) | pydantic schemas as Gemini `response_schema` |
| Vision-capable model (Ch13 multi-modal preview) | `gemini-2.5-flash-lite` + inline base64 image part |
| ACI typing (Ch3 §3.3.2) | All schemas in `src/schemas.py` |
| Offline-fallback invariant (repo-wide) | `src/llm.py` `make_llm()` / `canned()` |

## 7. Summary

This is the smallest of the three Ch1 projects and the cleanest illustration of a **PoC agent
pipeline**: image-in, structured-out, structured-in, structured-out. Its value isn't the agents —
it's the rigid schema discipline at each boundary, and the visible fragility of a synchronous chain
with no state, no retry and no checkpoint. Ch5 generalises the structured-output pattern across an
ingestion pipeline; Ch13 builds the multi-modal capability into a full personal agent; Ch17 takes
the same Gemini vision call into a fan-out/fan-in graph.

## 8. References

- Manuscript: Ch1 §1.6 (three Ch1 projects overview), `._File:` callouts for `src/schemas.ts` +
  `src/pipeline.ts` (ported here as `src/schemas.py` + `src/pipeline.py`).
- Code: `src/schemas.py`, `src/pipeline.py`, `src/llm.py`, `src/main.py`.
- External: [`google-genai`](https://googleapis.github.io/python-genai/) — Google Gemini API.
- Cross-chapter: Ch3 §3.3.2 (ACI), Ch5 (ingestion + validation), Ch13 (multi-modal personal agent),
  Ch17 (Gemini vision in a LangGraph fan-out).
