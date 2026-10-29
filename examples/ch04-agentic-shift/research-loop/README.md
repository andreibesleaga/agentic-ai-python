# Research Loop

Chapter 4 — [`The Agentic Shift`](../) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch04-agentic-shift/research-loop`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch04-agentic-shift/research-loop).

Stack: **anthropic** + **pydantic** (both already in the repo root `pyproject.toml`; no new
dependency).

## What it demonstrates

An autonomous ReAct research agent built directly on the `anthropic` SDK — no orchestration
framework, the whole loop fits in ~150 lines. Thought → Act → Observe, with real Anthropic
tool-calling, a mocked web search, and a JSON checkpoint written after every super-step so a
crashed or interrupted run resumes exactly where it stopped.

| Pattern | Where it lives |
| ------- | -------------- |
| **Tool-Calling / ACI** | `src/tools.py` — a pydantic model validates at the boundary |
| **ReAct Loop** | `src/loop.py` — `while state.iter < MAX_ITER` with Thought → Act → Observe |
| **State Checkpointing** | `src/checkpoint.py` — JSON file written after every super-step |
| **The LLM seam** | `src/llm.py` — real / offline / scripted clients behind one interface |
| **Actor Model embryo** | each `thread_id` owns its private state; no shared mutable globals |

See [`docs/PRODUCT.md`](./docs/PRODUCT.md) for the full PRD / SPEC / user stories / architecture.

## Module layout

```
src/
├── llm.py          # the Anthropic seam: SafeAnthropic, OfflineAnthropic, ScriptedAnthropic
├── tools.py        # WEB_SEARCH_TOOL schema + WebSearchInput (ACI boundary) + web_search()
├── checkpoint.py   # Checkpoint dataclass, load/save, CHECKPOINT_DIR
├── loop.py         # run_loop(): the ReAct loop, iteration ceiling, trace log
└── main.py         # CLI entry point
tests/
├── conftest.py         # puts src/ on sys.path for import-without-install
├── test_tools.py       # port of tests/tools.test.ts
├── test_checkpoint.py  # port of tests/checkpoint.test.ts
├── test_loop.py        # port of tests/loop.test.ts (scripted fake client)
├── test_llm.py         # the Python-only seam: offline-fallback invariant
└── live/test_smoke.py  # @pytest.mark.live — port of tests/loop.integration.test.ts
```

## Run offline

No environment variables needed — this is the default.

```bash
uv run python examples/ch04-agentic-shift/research-loop/src/main.py

# your own question
uv run python examples/ch04-agentic-shift/research-loop/src/main.py "Why ReAct?"
```

With no `ANTHROPIC_API_KEY`, `llm.make_client()` returns the deterministic `OfflineAnthropic`:
the loop still emits a `tool_use`, validates it at the ACI boundary, runs `web_search()`, feeds
the observation back, and answers — the complete ReAct path, zero network calls, exit code 0.

Every run writes `checkpoints/<thread-id>.json` (gitignored). To resume a session, reuse its id:

```bash
THREAD_ID=<previous-id> uv run python examples/ch04-agentic-shift/research-loop/src/main.py "..."
```

A checkpoint whose last turn is a completed assistant answer is returned from disk without
calling the model at all (`CACHED` in the trace).

## Run live (env vars)

```bash
cp examples/ch04-agentic-shift/research-loop/.env.example examples/ch04-agentic-shift/research-loop/.env
# edit that .env — set ANTHROPIC_API_KEY
export ANTHROPIC_API_KEY=sk-ant-...
uv run python examples/ch04-agentic-shift/research-loop/src/main.py
```

The identical loop code now calls Anthropic for real.

| Variable | Default | Purpose |
| -------- | ------- | ------- |
| `ANTHROPIC_API_KEY` | *(unset)* | Set it to go live. Unset = deterministic offline client. |
| `MODEL` | `claude-sonnet-4-6` | Model id (same name and default as the TypeScript original). |
| `ANTHROPIC_MODEL` | *(unset)* | House-convention alias; wins over `MODEL` when both are set. |
| `THREAD_ID` | `uuid4()` | Stable id resumes a previous session from its checkpoint. |
| `CHECKPOINT_DIR` | `<example>/checkpoints/` | Where checkpoint JSON files are written. |

If a live call fails (bad key, no network, rate limit), `SafeAnthropic` falls back to the same
deterministic script rather than crashing the loop.

## Test

```bash
# offline, deterministic, keyless — this is what CI runs
uv run pytest examples/ch04-agentic-shift/research-loop/tests -q

# live smoke tests (real API calls) — requires a real key
ANTHROPIC_API_KEY=sk-ant-... uv run pytest -m live \
    examples/ch04-agentic-shift/research-loop/tests/live -q
```

62 offline tests; the 5 live tests are marked `@pytest.mark.live` and deselected by the repo's
default marker filter. Every test points `CHECKPOINT_DIR` at pytest's `tmp_path`, so no test ever
writes into the repo tree.

## Simplifications vs the TypeScript version

- **`src/llm.py` is new.** `loop.ts` constructs `new Anthropic()` at import time and simply fails
  without a key. The Python port adds a seam module holding the repo-wide offline-fallback
  invariant (no key → deterministic scripted loop; key present but the call raises → the *same*
  deterministic loop, provider error never leaked). `MODEL` moved from `loop.ts` into that seam as
  `llm.model_id()`, read lazily so tests and `.env` can override it.
- **pydantic instead of zod.** `WebSearchInput` is a `BaseModel` with `Field(min_length=3)`;
  `model_validate()` raises `ValidationError` where the TypeScript raises `ZodError`. Same
  boundary, same reject-before-executing behaviour, same unknown-key-stripping default.
- **Content blocks are normalised to dicts** (`llm.content_blocks()`) as soon as a response comes
  back. TypeScript can `JSON.stringify` the SDK's block objects straight into a checkpoint; Python
  cannot, so pydantic blocks are flattened once (`model_dump(mode="json", exclude_none=True)`) and
  the rest of the loop only ever sees plain dicts. The checkpoint JSON is identical either way.
- **Checkpoint field naming.** The dataclass uses `thread_id` (Python casing) but the on-disk
  schema keeps the TypeScript keys exactly — `{"threadId", "messages", "iter"}` — so checkpoints
  are interchangeable between the two implementations.
- **Default checkpoint directory** is `<example>/checkpoints/` rather than the TypeScript
  `process.cwd() + "/checkpoints"`. Run commands in this repo are issued from the repo root, so a
  `cwd`-relative default would scatter JSON files at the root. `CHECKPOINT_DIR` overrides it,
  exactly as in TypeScript. The directory is gitignored (`checkpoints/*.json`), mirroring the TS
  `checkpoints/.gitkeep` layout.
- **Client injection** is `set_client()` (the twin of `_setClient`) *plus* an optional
  `run_loop(..., client=)` parameter; the TypeScript version has only the module-level hook.
- **Async surface.** `run_loop` and `web_search` are coroutines and the parallel tool calls use
  `asyncio.gather`, mirroring the TypeScript `Promise.all` — matching this port's convention
  (async only where the TypeScript awaits concurrently). Tests call `asyncio.run(...)` from plain
  sync test functions, so no `pytest-asyncio` mode configuration is needed.
- **Test-suite shape.** All four TypeScript suites are ported case-for-case: tools 16 → 16,
  checkpoint 8 → 14 (its `iter` loop became 4 parametrized cases, plus one added on-disk-schema
  assertion and two `CheckpointStore.from_env()` cases for `CHECKPOINT_DIR`), loop 18 → 20
  (added: a `client=` parameter injection case, and a check that the ceiling request drops
  `tools` and appends the best-effort prompt), integration 5 → 5 live.
  `tests/test_llm.py` (12 cases) is new — it covers the Python-only seam.
- **The scripted response builders live in `src/llm.py`** (`text_message`, `tool_use_message`,
  `ScriptedAnthropic`) instead of being redefined inside the test file, because the offline client
  and the test fake need the same canned shapes. Behaviour matches `mockClient` in
  `tests/loop.test.ts`: ordered queue, records every call, raises loudly when drained.
- **Model id kept as-is.** The default is still `claude-sonnet-4-6`, read out of the TypeScript
  original so both versions call the same model — not the model this repo would pick for new code.
- The mocked `web_search()` keeps the TypeScript 120 ms simulated latency
  (`tools.SEARCH_LATENCY_SECONDS`), so the offline suite takes a few seconds rather than
  milliseconds.

## License

MIT — see [LICENSE](../../../LICENSE).
