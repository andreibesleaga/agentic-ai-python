# Eco-Pharma Redesigner (Python)

Chapter 1 — [`The Agentic AI Landscape`](../) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch01-landscape/eco-pharma-redesigner`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch01-landscape/eco-pharma-redesigner).

Stack: **`google-genai`** (Gemini) + **`pydantic`** — both already in the repo root
`pyproject.toml`. Zero new dependencies.

## What it demonstrates

A three-agent packaging-redesign pipeline, run as one synchronous chain:

```
image + drug specs -> Vision Agent -> ESG Agent -> Auditor/Synthesizer -> final JSON report
```

1. **Vision Agent** — one multimodal Gemini call: the packaging photo goes up as an *inline base64
   image part* alongside the prompt, and comes back as `currentMaterials[]` +
   `chemicalConstraints[]`.
2. **ESG Agent** — proposes three sustainable alternative materials, each with a reason and a 1–10
   sustainability score.
3. **Auditor & Synthesizer** — cross-references the proposals against the drug's constraints,
   rejects the unsafe ones with a stated reason, and emits the approved redesign.

Every hop is a *structured* call: the pydantic schema is handed to Gemini as its `response_schema`,
so the model is constrained at generation time and validated again on the way back — the same
discipline zod enforces in the TypeScript original.

The chapter uses this shape as the **PoC Trap**: it is the easiest multi-agent architecture to
write and the hardest to operate — one synchronous chain, no state, no retries, no checkpoint, and
one failed hop loses the whole run. Much of what the rest of the book builds exists because this
shape stops scaling.

See [`docs/PRODUCT.md`](./docs/PRODUCT.md) for the PRD / SPEC / user stories / architecture.

## Module layout

```
src/
├── schemas.py      # pydantic contracts: VisionOutput, EsgOutput, FinalReport (camelCase on the wire)
├── llm.py          # the Gemini seam: GeminiLlm (live) | CannedLlm (offline), make_llm()
├── pipeline.py     # the three agents - port of pipeline.ts, same prompts
└── main.py         # CLI entry point - port of index.ts
fixtures/
├── blister_pack.png  # 1.2 kB packaging photo stand-in, sent as the inline image part
└── analysis.json     # the canned three-stage analysis replayed offline
tests/
├── conftest.py       # puts src/ on sys.path for import-without-install
├── test_llm.py       # the seam: fixture replay, key-driven selection, never-crash fallback
├── test_pipeline.py  # ported TS pipeline tests + prompt fidelity + end-to-end
└── live/test_smoke.py  # @pytest.mark.live - one real Gemini run, excluded by default
```

## Run offline

This is the default — no key, no network, no cost:

```bash
uv run python examples/ch01-landscape/eco-pharma-redesigner/src/main.py
```

It prints `mode: offline (canned fixture)`, walks the three agents, and dumps the final report JSON.
Exits `0`.

## Run live (env vars)

```bash
cp examples/ch01-landscape/eco-pharma-redesigner/.env.example \
   examples/ch01-landscape/eco-pharma-redesigner/.env
$EDITOR examples/ch01-landscape/eco-pharma-redesigner/.env   # set GOOGLE_API_KEY
uv run python examples/ch01-landscape/eco-pharma-redesigner/src/main.py
```

| Variable | Purpose | Offline default |
| -------- | ------- | --------------- |
| `GOOGLE_API_KEY` | Gemini API key ([aistudio.google.com](https://aistudio.google.com/apikey)). Presence of this **or** `GEMINI_API_KEY` is what flips the pipeline live. | unset → canned fixture |
| `GEMINI_API_KEY` | Accepted as an alias, matching the `google-genai` SDK's own convention. | unset |
| `GEMINI_MODEL` | Overrides the model id. | `gemini-2.5-flash-lite` (the TypeScript original's model) |

If a key is set but the call fails — expired key, no network, quota — the pipeline degrades to the
**same** canned fixture instead of crashing. That invariant is tested
(`test_live_call_failure_falls_back_to_the_same_fixture`).

## Test

```bash
# offline, deterministic, no key needed (this is what CI runs)
uv run pytest examples/ch01-landscape/eco-pharma-redesigner/tests -q

# live smoke test (one real Gemini pipeline run) - requires a key
GOOGLE_API_KEY=... uv run pytest -m live \
    examples/ch01-landscape/eco-pharma-redesigner/tests/live -q
```

18 offline tests. `tests/test_pipeline.py` carries the translations of the two TypeScript cases
(`ESGAgent generates proposals based on context`, `AuditorAgent successfully rejects invalid
materials`) plus prompt-fidelity and end-to-end coverage; `tests/test_llm.py` covers the seam.

## Simplifications vs the TypeScript version

- **SDK.** The Vercel AI SDK (`ai` + `@ai-sdk/google`) has no Python equivalent, so structured
  generation goes through the official `google-genai` client directly:
  `client.models.generate_content(model=..., contents=[prompt, Part.from_bytes(...)],
  config={"response_mime_type": "application/json", "response_schema": Model})`. Same model
  (`gemini-2.5-flash-lite`), same prompts, same output JSON — one less abstraction layer.
- **Validation.** pydantic replaces zod. Field names stay camelCase on the wire via a
  `to_camel` alias generator, so the printed report is byte-comparable with the TypeScript one.
  `sustainabilityScore` is a `float` because zod's `z.number()` is not integer-only.
- **The `llm` seam is a parameter, not a module import.** The TypeScript tests patch the `ai` module
  with `mock.module(...)`; here every agent takes its `llm` as its first argument, so tests inject a
  stub with no patching. This also gives the port its offline mode, which the TypeScript original
  does not have: `make_llm()` returns `CannedLlm` when no key is set.
- **Offline fallback added.** The TypeScript version requires `GOOGLE_GENERATIVE_AI_API_KEY` to run
  at all (its tests mock the SDK instead). This port runs the full pipeline with no key by replaying
  `fixtures/analysis.json`, and falls back to that same fixture if a live call raises — the
  repo-wide keyless-green invariant.
- **Env var name.** `GOOGLE_API_KEY` / `GEMINI_API_KEY` (what the `google-genai` SDK itself reads)
  instead of the Vercel-SDK-specific `GOOGLE_GENERATIVE_AI_API_KEY`.
- **Real image fixture.** The TypeScript entry point inlines a 1×1 transparent pixel as its "photo".
  This port ships a 1.2 kB generated PNG of a blister pack, so the live path has something to
  actually describe. It is a schematic drawing, not a photograph — offline output is the fixture
  either way.
- **Console output** drops the emoji prefixes (`🚀`, `👁️`, `🌱`, `⚖️`) for terminal portability, and
  adds a `mode:` line so a reader can see at a glance whether the run was live or canned. The
  TypeScript `try/catch` around the pipeline is gone because the seam cannot raise.
- **Architecture diagrams** are not duplicated here; `docs/PRODUCT.md` links to the TypeScript
  original's `docs/` (the architecture is unchanged, but those diagrams name the Bun/Vercel stack).

## Cross-chapter ties

| Chapter | Connection |
| ------- | ---------- |
| Ch 3 §3.3.2 ACI | The schemas are the agent-computer interface, in its smallest form. |
| Ch 5 | Generalises structured output + validation across a whole ingestion pipeline. |
| Ch 13 `personal-agent` | Multi-modal input grows from one call into a full agent with tools. |
| Ch 17 `AgenticMedicalImagingHelper` | The same Gemini vision call, fanned out over a series with LangGraph. |

## License

MIT — see [LICENSE](../../../LICENSE).
