# Experience Buffer (Python)

Chapter 6 §6.7 — [`Perception and Cognitive Memory Patterns`](../../ch06-memory-patterns/) · Python port of the TypeScript original at
[`agentic-ai-architectures/examples/ch06-memory-patterns/experience-buffer`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch06-memory-patterns/experience-buffer).

A tiny prioritized **Experience Buffer**: a **SumTree** for O(log N) priority-weighted sampling,
pydantic-validated records, and a JSON file so the reflections survive a process restart. ~160 lines
of Python and zero new dependencies — `pydantic` is already in the repo root `pyproject.toml`.

## Product design

See [`docs/PRODUCT.md`](./docs/PRODUCT.md) for the unified PRD / SPEC / user stories / architecture.

## What it demonstrates

Four memory primitives in one small module (all in `src/buffer.py`):

| Primitive | Where to find it |
| --------- | ---------------- |
| **Validated episodic record** | `class Experience` (pydantic) |
| **SumTree for O(log N) sampling** | `class SumTree` → `sample()` |
| **Prioritized replay** | `ExperienceBuffer.sample(k)` |
| **Reflection persistence** | `ExperienceBuffer.add()` → `_persist()` |
| **Top-k eviction** | `_lowest_priority_index()` |

## Module layout

```
src/
├── buffer.py         # Experience, SumTree, ExperienceBuffer — the whole example
└── main.py           # CLI demo: 10 experiences in, 1000-trial sampling out
tests/
├── conftest.py       # puts src/ on sys.path for import-without-install
└── test_buffer.py    # the full port of the TypeScript buffer.test.ts, case for case
```

## Run offline

```bash
uv run python examples/ch06-memory-patterns/experience-buffer/src/main.py
```

Exits `0`. Expected output (deterministic — the demo seeds its RNG):

```
Stored 10 experiences.

Sampling 3 records x 1000 trials. Selection counts (top 5 by frequency):
  failure  priority=1.00  selected=467x (step 5: rejected, retry next time)
  failure  priority=1.00  selected=462x (step 1: rejected, retry next time)
  ...

Observation: failures (priority 1.0) are replayed ~5x more often than successes (priority 0.2).
```

## Run live (env vars)

There is nothing live to run. This example makes no LLM or network call and reads no environment
variable — see [`.env.example`](./.env.example).

## Test

```bash
uv run pytest examples/ch06-memory-patterns/experience-buffer/tests -q
```

5 tests, keyless, offline, deterministic. There is no `tests/live/` directory: nothing here can be
run "live".

### Acceptance criteria (Table 6-4)

| # | Criterion | How it's verified |
| - | --------- | ----------------- |
| (a) | `sample` in O(log N); `add` / `update_priority` are O(N) bounded by capacity | `test_a_...`: 1024 adds + 8192 samples complete in ~5s |
| (b) | High-priority surfaced more than uniform | `test_b_...`: priority-1.0 entries selected 10.0× more than priority-0.1 |
| (c) | Reflections persist across restarts | `test_c_...`: write, then a new `ExperienceBuffer` reloads the same reflection |
| (d) | Eviction preserves top-k | `test_d_...`: the lowest-priority entry is always the one evicted |

## How Ch 7 uses this

The Ch 7 [`validation-reasoning-loop`](../../ch07-reasoning-decision-patterns/validation-reasoning-loop/)
vendors a **byte-identical copy** of `src/buffer.py` into its own `src/buffer.py` — a deliberate copy,
not an import across examples, so each example stays self-contained. That is exactly what the
TypeScript companion does with `buffer.ts`. When the loop's validator rejects a plan or a tool
raises, the failure is written there with a verbalized reflection so the next reasoning pass can
learn from it.

## Simplifications vs the TypeScript version

- **Validation: pydantic instead of zod.** `ExperienceSchema.parse(e)` becomes
  `Experience.model_validate(e)` — same "parse at the boundary, raise on a malformed record"
  contract, same field set, same `priority >= 0` and `outcome ∈ {success, failure}` constraints.
  pydantic is already a root dependency, so this stays a zero-new-dependency port. (The scaffold
  README said "stdlib only"; pydantic keeps the code shape closest to the zod original and adds
  nothing to `pyproject.toml`.)
- **`add()` accepts a dict as well as an `Experience`.** In TypeScript the record is a plain object
  literal that only becomes validated at `add()`; in Python a pydantic model validates at
  construction, so `add()` takes `Experience | dict` to preserve the "malformed record reaches
  `add()` and is rejected there" behaviour the TypeScript test exercises.
- **Injectable RNG.** `ExperienceBuffer(capacity, path, rng=random.Random(seed))`. The TypeScript
  version calls `Math.random()` directly inside `sample()`; the house determinism rule forbids bare
  `random.*` in logic, so the RNG is a constructor argument defaulting to a module-level instance.
  Every test seeds it, which is why the (b) ratio assertion is exact rather than statistical.
- **`sample(k)` also guards `k <= 0`.** TypeScript's `total / 0` is `Infinity` and harmlessly skips
  the loop; Python would raise `ZeroDivisionError`. One extra condition, no behaviour change for
  `k >= 1`.
- **Timestamps are supplied by the caller, and the demo uses a fixed base.** `ts` is a field on the
  record, never read from the clock inside the buffer. `src/main.py` uses a constant epoch base and a
  seeded RNG so the demo prints identical numbers on every run; the TypeScript demo uses `Date.now()`
  and `Math.random()` and drifts run to run.
- **Test (a)'s time bound is 60s, not the TypeScript 5s.** Same smoke check for the O(log N) shape;
  every `add` re-serialises the whole buffer to JSON, and CPython's `json` + pydantic round-trip is
  slower than Bun's (measured ~5s standalone and ~11s on a loaded machine, vs ~1s there). The bound
  is a crash-guard, not a benchmark.
- **Method names snake_cased:** `updatePriority` → `update_priority`. `size()`, `list()`, `add()`,
  `sample()` keep their names. Private helpers gain the leading underscore (`_persist`, `_load`,
  `_lowest_priority_index`).
- **On-disk JSON format is unchanged.** The array of `capacity` slots with `null` holes, 2-space
  indent, and an omitted `reflection` when there is none — a `buffer.json` written by either version
  is readable by the other.

## Environment variables

- None. This example reads no environment variable and makes no LLM/API call.

## License

MIT — see [LICENSE](../../../LICENSE).
