# Validation Reasoning Loop (Python)

Chapter 7 §7.11 — [`Reasoning and Decision Patterns`](../../ch07-reasoning-decision-patterns/) · Python port of the TypeScript original at
[`agentic-ai-architectures/examples/ch07-reasoning-decision-patterns/validation-reasoning-loop`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch07-reasoning-decision-patterns/validation-reasoning-loop).

The loop runs the §7.8 flow: **propose → validate → score → execute → reflect**. The validator
(§7.6.2 Soft Symbolic Control) gates every plan before any tool fires. Rejections force the proposer
to try again, up to a fixed cap. Failures land in the Ch 6 Experience Buffer with a verbalized
reflection attached. ~410 lines of code (including the vendored buffer), zero new dependencies (`pydantic` and `httpx` are already
repo root dependencies).

## Product design

See [`docs/PRODUCT.md`](./docs/PRODUCT.md) for the unified PRD / SPEC / user stories / architecture.

## What it demonstrates

| Primitive | Where to find it |
| --------- | ---------------- |
| **System-1 hypothesis generation** | `src/propose.py` — `make_llm_proposer` / `make_scripted_proposer` |
| **System-2 constraint validation** (Soft Symbolic Control, §7.6.2) | `src/loop.py` → `validate()` |
| **Meta-cognitive scoring** (§7.8 step 4) | `src/loop.py` → `score()` |
| **Async execution with per-step error capture** | `src/loop.py` → the `try/except` inside `run_reasoning_loop` |
| **Reflection persistence** (§6.4) | `ctx.buffer.add(...)` — writes into the vendored Ch 6 Experience Buffer |
| **The LLM seam** | `src/llm.py` — key present / key absent / call fails, all handled in one place |

## Module layout

```
src/
├── buffer.py     # VENDORED, byte-identical copy of ch06 experience-buffer/src/buffer.py
├── loop.py       # Step/Plan schemas, validate(), score(), run_reasoning_loop()
├── propose.py    # the 3 scripted plans + make_scripted_proposer() + make_llm_proposer()
├── llm.py        # the OpenRouter seam and its offline-fallback invariant
├── tools.py      # mock toolset: search / validate-evidence / draft / execute / boom
└── main.py       # CLI demo
tests/
├── conftest.py     # puts src/ on sys.path for import-without-install
├── test_loop.py    # the full port of the TypeScript loop.test.ts, case for case
├── test_propose.py # port of the TypeScript propose.test.ts: the proposer's stateful fallback
├── test_llm.py     # the seam's offline-fallback invariant (no TypeScript counterpart)
└── live/
    └── test_smoke.py  # @pytest.mark.live — one real OpenRouter call, excluded by default
```

### The vendored buffer

`src/buffer.py` is a **byte-identical copy** of
[`../../ch06-memory-patterns/experience-buffer/src/buffer.py`](../../ch06-memory-patterns/experience-buffer/src/buffer.py)
— a deliberate copy, not an import and not a workspace dependency, so each example stays
self-contained and runnable on its own. This mirrors exactly what the TypeScript companion does with
`buffer.ts`. Verify with:

```bash
cmp examples/ch06-memory-patterns/experience-buffer/src/buffer.py \
    examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/src/buffer.py
```

Both copies carry the same header docstring naming the vendoring relationship, which is why they stay
identical. **If you edit one, re-copy it to the other.** (The TypeScript originals drifted by two
comment lines; the Python copies are held exactly equal.)

## Run offline

```bash
uv run python examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/src/main.py

# with your own goal
uv run python .../src/main.py "Summarise the Outer Space Treaty in one paragraph."
```

Exits `0` with no key set. Expected output (scripted proposer, fully deterministic):

```
Validation Reasoning Loop - proposer: scripted (no API key)

Goal: Draft a one-paragraph briefing about the Vienna Convention.

Loop iterations: 3
Plan accepted (3 steps):
  1. search({"query":"topic"}) - evidence: seed-source
     result: {"tool":"search","query":"topic","hits":["doc-A","doc-B"]}
  2. validate-evidence({"ids":["doc-A"]}) - evidence: doc-A
     result: {"tool":"validate-evidence","ok":true,"citations":["doc-A"]}
  3. draft({"topic":"topic"}) - evidence: doc-A
     result: {"tool":"draft","topic":"topic","words":120}

Experience Buffer reflections written (0):
```

Iterations = 3 because the loop rejects the first plan (a step with no evidence — the schema gate),
rejects the second (`meta-cognitive-score-too-low`: the required `validate-evidence` tool is
missing), and accepts the third.

## Run live (env vars)

```bash
cp examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/.env.example \
   examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/.env
export OPENROUTER_API_KEY=sk-or-...
uv run python examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/src/main.py
```

| Variable | Required | Default | Effect |
| -------- | -------- | ------- | ------ |
| `OPENROUTER_API_KEY` | no | *(unset)* | Set → the plan proposer calls a real LLM. Unset → deterministic scripted proposer. |
| `OPENROUTER_MODEL` | no | `~anthropic/claude-haiku-latest` | Overrides the model the proposer uses (same default as the TypeScript original). |

The defaults are OpenRouter's rolling aliases, which always point to the newest model of a family; the book prints `google/gemini-2.5-flash` and `google/gemini-2.5-pro`, which OpenRouter stopped serving in December 2026. Set the variable to pin a specific model.

Any failure of the live call — missing key, non-2xx, timeout, unparseable JSON — falls back to the
identical scripted proposer. One scripted proposer lives for the whole run, so the fallback still
converges in 3 iterations. The loop never crashes because a provider was unreachable, and no
provider error leaks into the reasoning trace.

## Test

```bash
# offline, deterministic, no key needed (this is what CI runs)
uv run pytest examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/tests -q

# live smoke tests — requires OPENROUTER_API_KEY
OPENROUTER_API_KEY=sk-or-... uv run pytest -m live \
    examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/tests/live -q
```

14 offline tests (6 ported from `loop.test.ts`, 4 from `propose.test.ts`, 4 seam tests), 2 live
tests deselected by default.

### Acceptance criteria (Table 7-4)

| # | Criterion | How it's verified |
| - | --------- | ----------------- |
| (a) | Every plan passes the validator before any tool fires | `test_a_...`: only the accepted plan's tools appear in the dispatch trace |
| (b) | Failed validation re-proposes up to a deterministic cap | `test_b_...`: scripted proposer converges in 3 iterations; `max_iter=2` forces failure |
| (c) | Every executed step records evidence citations | `test_c_...`: `len(step.evidence) >= 1` on every executed step |
| (d) | Rejections + reflections persist into the Ch 6 buffer | `test_d_...`: step failure and iteration-ceiling failure both produce reflections in the vendored buffer |

## Composition with Ch 6

The loop's `ctx.buffer` is the vendored, standalone Ch 6 `ExperienceBuffer` — when a step fails, the
reflection lands in a local SumTree-backed JSON file. **This is the chapter's central pedagogical
move:** the reasoning loop = Ch 4 Loop pattern + Ch 4 Evaluator-Optimizer + Ch 6 Experience Buffer,
composed.

## Simplifications vs the TypeScript version

- **Schemas: pydantic instead of zod.** `PlanSchema.safeParse(candidate)` becomes
  `Plan.model_validate(candidate)` inside a `try/except ValidationError` — the same "schema gate
  first, `schema-invalid` rejection on failure" behaviour. Same field set, same
  `evidence` min-length-1 and `steps` min-length-1 constraints.
- **`LoopResult` is one dataclass, not a discriminated union.** TypeScript's
  `{ ok: true; plan; results } | { ok: false; error; partial? }` becomes a single dataclass with the
  union's fields optional, plus `assert`/`is not None` narrowing at the call sites. Python has no
  discriminated-union narrowing on a boolean field.
- **`validate()` is reached with an empty-evidence step only via `model_construct`.** In TypeScript
  the test casts (`as Step`) past the schema; the Python test uses pydantic's
  `Step.model_construct(...)`, which is the same "skip validation for this one object" escape hatch.
  In normal operation the schema gate fires first and the plan is rejected as `schema-invalid` — true
  of the TypeScript original too (its "missing-evidence" comment on scripted plan 1 is aspirational;
  the schema gate rejects it first). Behaviour and iteration count are identical either way.
- **The redundant-call signature uses explicit JSON separators.** `json.dumps(args,
  separators=(",", ":"))` reproduces JavaScript's `JSON.stringify` spacing exactly, so a Python and a
  TypeScript run compute the same signature string. Factored into one `_signature()` helper rather
  than the TypeScript's two inline copies.
- **Injectable clock.** `LoopContext.now` defaults to a real epoch-milliseconds clock (`Date.now()`
  equivalent) and is replaced with a fixed clock in every test, per the house determinism rule. The
  TypeScript version calls `Date.now()` inline.
- **HTTP transport: `httpx` rather than the `openai` SDK.** The TypeScript original issues a raw
  `fetch` against `https://openrouter.ai/api/v1/chat/completions`; `httpx.AsyncClient` mirrors that
  request 1:1 (same URL, headers, `response_format`, `max_tokens: 600`). `httpx` is already a repo
  root dependency, so the example adds no new one.
- **The live call is isolated in `src/llm.py`.** The TypeScript keeps `fetch` inline in
  `propose.ts`; the house convention puts every LLM touchpoint behind a per-example seam that returns
  `None` (rather than raising) on any failure. `propose.py` keeps the TypeScript module's role —
  scripted plans plus prompt construction — and is a two-line fallback on top of the seam.
- **`tests/test_llm.py` has no TypeScript counterpart.** Four tests pinning the offline-fallback
  invariant, which the TypeScript exercises only implicitly.
- **`src/buffer.py` is vendored byte-for-byte**, and unlike the TypeScript pair (which drifted by two
  comment lines) the two Python copies are held exactly equal — see [above](#the-vendored-buffer).
  All of that file's own simplifications vs the TypeScript buffer are documented in the
  [ch06 README](../../ch06-memory-patterns/experience-buffer/README.md#simplifications-vs-the-typescript-version).
- **`REQUIRED_TOOLS` is a tuple** (`("search", "validate-evidence")`), the Python analogue of
  TypeScript's `as const` array; call sites do `list(REQUIRED_TOOLS)` exactly as the TypeScript does
  `[...REQUIRED_TOOLS]`.

## Differences from the manuscript snippet (§7.11.4)

Inherited unchanged from the TypeScript original:

- `ctx.buffer` is typed as the real `ExperienceBuffer` (the manuscript uses an `any` adapter); test
  (d) verifies persistence through the vendored Ch 6 module.
- The proposer is split out into `src/propose.py` with both an LLM-backed implementation and a
  scripted fallback — the manuscript leaves `propose` abstract.
- A small mock toolset (`src/tools.py`) is added so the loop can actually execute steps in the demo
  and tests; the manuscript treats `dispatch` as abstract.

## License

MIT — see [LICENSE](../../../LICENSE).
