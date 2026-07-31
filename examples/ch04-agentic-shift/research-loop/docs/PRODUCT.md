# Research Loop — Product Design (Python)

> Companion document for **Chapter 4 §4.8** of *Agentic AI Architectures: Multi-Agent System
> Patterns with TypeScript*. This is the Python replica of
> `agentic-ai-architectures/examples/ch04-agentic-shift/research-loop/docs/PRODUCT.md` — same
> product design, Python stack (`anthropic` + `pydantic`).

## 1. Summary

A minimal autonomous ReAct loop — Think → Act → Observe — built on the Anthropic Messages API
with file-based checkpointing. Demonstrates the **agentic shift** itself: a fixed classical
pipeline replaced by a model-driven loop that decides when to call tools, when to stop, and how
to recover after a crash. About 250 lines of Python across `loop.py` (~150), `llm.py`,
`tools.py`, `checkpoint.py`.

## 2. PRD — Product Requirements

- **Audience.** A developer who has used the `anthropic` SDK for single-turn calls and wants the
  smallest honest example of a multi-step research loop.
- **Problem.** A single-shot `messages.create()` call cannot iterate: it cannot search, observe,
  and continue. Classical scripts can't reason about when to stop.
- **Goals.** (a) a strict ReAct loop with an iteration ceiling; (b) one pydantic-typed tool
  (`web_search`); (c) durable checkpoint after every super-step; (d) deterministic re-entry if
  interrupted; (e) returns a final text answer; (f) runs keyless and offline with the same code
  path.
- **Non-goals.** Multiple tools; multi-agent teams; vector retrieval; production observability —
  all deferred to later chapters.
- **Acceptance criteria.** (a) loop bounded by `MAX_ITER = 6`; (b) checkpoint round-trip
  (write → kill → resume) returns the cached answer when the assistant turn was already terminal;
  (c) tool input is pydantic-validated at the ACI boundary; (d) returns best-effort text on the
  iteration ceiling instead of crashing; (e) the whole test suite is green with no API key, no
  network.

## 3. SPEC — Functional & Non-Functional

**Functional**

- `run_loop(thread_id, user_goal, client=None) -> str` — the entry point (a coroutine).
- Checkpoint format: `{"threadId": str, "messages": [...], "iter": int}`, JSON-serialised to
  `<example>/checkpoints/<thread_id>.json` — byte-compatible with the TypeScript original, so a
  checkpoint written by either implementation is readable by the other.
- Tool definition: `WEB_SEARCH_TOOL` with `class WebSearchInput(BaseModel): query: str =
  Field(min_length=3)`.
- `set_client(c)` / the `client=` parameter inject a fake client; `llm.make_client()` chooses
  between the real and the deterministic client.

**Non-functional**

- Python ≥ 3.11, `from __future__ import annotations`, modern typing, `ruff` (E,F,I,UP,
  line-length 100) and `mypy` clean.
- No network at test time — the offline suite injects `ScriptedAnthropic`; live tests are marked
  `@pytest.mark.live` and deselected by the repo's default marker filter.
- Determinism: no wall-clock or randomness in logic or assertions. The trace timestamp takes an
  injectable `now` callable; the checkpoint directory is read lazily from `CHECKPOINT_DIR` so
  every test writes into pytest's `tmp_path`.
- Deterministic re-entry: replaying the same checkpoint produces the same return value if the
  assistant turn was terminal.

**Out-of-scope**

- Multiple concurrent loops; distributed checkpointing; LLM-graded answer evaluation.

## 4. User Stories

1. *As a developer, I want a one-function ReAct loop so that I can read the agentic shift
   end-to-end in ~100 lines.*
   - Given a `user_goal` and a fresh `thread_id`, when `run_loop(thread_id, goal)` runs, it
     iterates ≤ 6 times, calls `web_search` zero or more times, and returns a text answer.

2. *As a developer, I want durable checkpointing so that a crashed run resumes without losing
   progress.*
   - Given a checkpoint with `iter=2` and a terminal assistant turn, when `run_loop()` is
     re-invoked with the same `thread_id`, it returns the cached text immediately without calling
     the model.

3. *As a developer, I want tool inputs validated at the ACI boundary so that malformed model
   output doesn't reach my code.*
   - Given a `tool_use` block with `input = {"query": ""}`, when execution reaches
     `WebSearchInput.model_validate(...)`, pydantic raises before `web_search` is called.

4. *As a developer, I want an iteration ceiling so that runaway loops can't burn unbounded
   tokens.*
   - Given the loop runs `MAX_ITER` times without a terminal turn, when control falls through,
     the loop sends one final "best-effort" prompt (tool-less) and returns its text.

5. *As a developer with no API key, I want to read and run the example anyway.*
   - Given `ANTHROPIC_API_KEY` is unset, when `main.py` runs, `llm.make_client()` returns the
     deterministic `OfflineAnthropic`, the full Thought → Act → Observe → Answer path executes,
     and the process exits 0.

## 5. Architecture

**Context.** One process, one thread id, one tool. The model is reached only through the
`src/llm.py` seam; the file system holds the only durable state.

```
   CLI (src/main.py)
        │  question + thread_id
        ▼
   run_loop (src/loop.py) ──────► llm.py seam ──► Anthropic API  (key set)
        │        ▲                      └───────► OfflineAnthropic (keyless / call failed)
        │        │ observation
        ▼        │
   tools.py: WebSearchInput.model_validate() → web_search()
        │
        ▼
   checkpoint.py → <example>/checkpoints/<thread_id>.json
```

**Runtime — Think / Act / Observe.**

1. `load_checkpoint(thread_id)`; seed the user goal on a fresh thread, or return the cached
   answer if the saved session already ended with a terminal assistant turn.
2. `messages.create(model, max_tokens=1024, tools=[WEB_SEARCH_TOOL], messages=...)`.
3. No `tool_use` block → join the text blocks, checkpoint, return.
4. Otherwise validate every `tool_use` input, run the searches concurrently (`asyncio.gather`),
   append **one** user message carrying all `tool_result` blocks, `iter += 1`, checkpoint, repeat.
5. At `iter == MAX_ITER`, send one final tool-less request with the best-effort prompt and return
   its text.

**Components.**

| Module | Responsibility |
| ------ | -------------- |
| `src/main.py` | CLI: question from `argv[1]`, thread id from `THREAD_ID` or `uuid4()` |
| `src/loop.py` | The ReAct loop, iteration ceiling, trace log, client injection hook |
| `src/tools.py` | `WEB_SEARCH_TOOL` schema, `WebSearchInput` ACI boundary, `web_search()` stub |
| `src/checkpoint.py` | `Checkpoint` dataclass, `load_checkpoint` / `save_checkpoint`, `CHECKPOINT_DIR` |
| `src/llm.py` | The Anthropic seam: real / offline / scripted clients, response normalisation |

## 6. Implementation Map

| Chapter primitive (§) | Implementation |
|------------------------|-----------------|
| ReAct loop (§4.4) | `run_loop()` in `src/loop.py` |
| Tool / ACI boundary (§3.3.2) | `WEB_SEARCH_TOOL` + `WebSearchInput.model_validate()` |
| State Checkpointing (§4.6) | `load_checkpoint` / `save_checkpoint` in `src/checkpoint.py` |
| Iteration ceiling | `MAX_ITER = 6` + best-effort branch |
| Test-time injectability | `set_client()` and the `run_loop(..., client=)` parameter |
| Offline-fallback invariant (Python-only) | `llm.make_client()`, `OfflineAnthropic`, `SafeAnthropic` |

## 7. Summary

This project is intentionally the **smallest honest agent loop** in the book. Everything bigger —
multi-agent teams (Ch8/9), verifier agents (Ch14), validation gates (Ch7), governance proxies
(Ch15) — composes around exactly this shape: a model loop with typed tools and a durable
checkpoint. Ch7's `validation-reasoning-loop` is the immediate next step, wrapping each turn with
a System-2 validator + reflection-augmented buffer write.

## 8. References

- Manuscript: Ch4 §4.4 (Loop Pattern), §4.5 (Evaluator-Optimizer), §4.6 (State Checkpointing),
  §4.8 (this hands-on listing).
- Code: `src/loop.py`, `src/checkpoint.py`, `src/tools.py`, `src/llm.py`, `src/main.py`; tests
  under `tests/`.
- TypeScript original: `agentic-ai-architectures/examples/ch04-agentic-shift/research-loop/`.
- Cross-chapter: Ch6 §6.4 (failure-as-catalyst memory), Ch7 §7.11 (validated wrapper), Ch14 §14.9
  (observability + budget).
