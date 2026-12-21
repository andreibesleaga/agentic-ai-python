# Known differences from the TypeScript original

This repository is an **experimental Python replica** of
[`agentic-ai-architectures`](https://github.com/andreibesleaga/agentic-ai-architectures), the
print-locked companion code for *Agentic AI Architectures: Multi-Agent System Patterns with
TypeScript* (Wiley, First Edition). The book's code is TypeScript; **that** repo is the print reference, not
this one.

Every example here ships its own *Simplifications vs the TypeScript version* section — read that
first for per-example detail. This file records the differences that apply repo-wide, plus the ones
big enough to be worth knowing before you compare a Python file to its TypeScript sibling.

## Repo-wide differences

- **Keyless-offline is mandatory here.** Every example runs its full suite *and* its CLI entry point
  with no API keys set: each LLM touchpoint falls back to deterministic output when no key is
  present, and to the *same* output when a key is present but the call fails (except the two
  samplers, `patterns-sampler` and `archetype-arena`; see the README's Conventions). Several
  TypeScript examples simply exit with an error when a key is missing. Where that changed an exit
  code it is noted in the example's README (most visibly Chapter 17, which exits 0 offline rather
  than 1).
- **Dependency pins are not tied to the print.** Both repos pin exact versions. The TypeScript pins
  keep the printed listings reproducible. Here `pyproject.toml` pins every dependency (`==`) to the
  version `uv.lock` resolves; this replica is not print-referenced, so those pins move with
  same-major bumps on the `updates` branch.
- **Frontends are not ported.** No Next.js, React or CopilotKit anywhere. Chapter 1's
  `customer-support` becomes a supervisor-pattern CLI and Chapter 1's `enterprise-risk-auditor`
  becomes a sequential CLI pipeline; both keep the agent logic and drop the delivery stack.
- **Most chapter-level READMEs are not ported.** The TypeScript repo has one per chapter folder;
  [examples/README.md](./examples/README.md) lists the four that exist here. The other chapters'
  notes, including the governance dictionary in the TypeScript
  `ch17-ethics-alignment-sustainability/README.md`, are in the TypeScript repo and the book.
- **One pytest process per example.** Examples are import-isolated, so top-level module names
  (`llm.py`, `trace.py`, …) repeat across them and collide in a single process. Run each example's
  suite on its own; CI loops accordingly.
- **A module named `types.py` is impossible.** Each example puts its own `src/` on `sys.path`, and
  the stdlib `types` module is already imported before user code runs, so `from types import X`
  would silently resolve to the standard library. Ports that needed one use a qualified name:
  `a2a_types.py`, `agent_types.py`, `ingestion_types.py`, `state.py`.
- **Test counts are higher than the TypeScript originals.** Every TypeScript case is ported,
  except the cases for the delivery stack that the `customer-support` redesign drops (see its
  README); the surplus covers the offline-fallback machinery and the injected seams that make it
  testable (e.g. Chapter 15: 121 tests vs 88; Chapter 17: 170 vs 91; TypeScript `updates`
  counted 2026-10-30).

- **Chapter 2's example goes beyond its upstream original.** In the TypeScript repo
  `ch02-environment` is a monorepo / devcontainer setup whose only runnable part is the small
  `apps/agent-console` smoke-test app, which prints an environment report built from
  already-resolved settings and checks nothing on the machine. This replica turned it into an
  `agent-console` CLI that probes the machine — a chapter about your environment is better taught
  by a probe you can run than by a directory layout you read. It is a port that grew on purpose,
  not a port that drifted.

## Libraries with no Python equivalent

| TypeScript | Python | Consequence |
|---|---|---|
| KaibanJS (Chapter 8) | none | The kanban framework is re-implemented from scratch (~150 lines of code, 272 with comments and blank lines): same statuses, same `{taskResult:taskN}` interpolation, same BLOCKED → validate → resume cycle. The offline fake demonstrates **board mechanics, not extraction quality** — the README says so explicitly. |
| LangGraph.js (Chapter 17) | `langgraph` | Strong parity. `Send` fan-out and fan-in are faithful; the state schema is kept minimal (list-append reducers only) because `Send` semantics differ slightly between the two. |
| Vercel AI SDK `generateObject` / `embed` | `openai` + `pydantic` | JSON-schema response format plus validation at the boundary. |
| `bun:sqlite` / `better-sqlite3` | stdlib `sqlite3` | No behavioural difference for these examples. |
| `sharp` | `Pillow` | Chapter 17 image resize/encode. |
| `grammy` (Telegram) | `python-telegram-bot` | Optional extra; unset `TELEGRAM_BOT_TOKEN` and Chapter 13 runs CLI-only. |

## Verified equivalences

Where a port could be checked against the original directly, it was:

- **Chapter 11 (A2A)** — the Python vendor was driven by the *TypeScript* concierge and the
  TypeScript vendor by the *Python* concierge; both full round trips. Agent-card JSON and SSE stream
  bodies are **byte-identical** (port and task UUID normalised), as is the 401 path. Byte-identity
  comes from serialising with `separators=(",", ":")` to match `JSON.stringify`.
- **Chapter 15** — `policies.yml` and the test fixtures are `diff`-identical to the TypeScript
  files; the audit JSON is byte-compatible with the TypeScript writer, key order and
  `undefined`-omission included.
- **Chapter 17** — the disclaimer text, both prompt builders and both Markdown report templates are
  byte-identical to the TypeScript.
- **Chapters 6 & 7** — the vendored buffer copies are verified byte-identical with `cmp`.

## Deliberate divergences worth flagging

- **Chapter 14** keeps the TypeScript's two-SDK split (`anthropic` for the verifier, `openai` for
  the loop). That is not redundancy: running the verifier on a different SDK *and* model family is
  what makes the chapter's Byzantine-fault argument.
- **OpenRouter model defaults** differ from the ones printed in the book. The book prints
  `google/gemini-2.5-flash`, `google/gemini-2.5-pro` and similar versioned ids; OpenRouter stopped
  serving the Gemini 2.5 ids in December 2026, so the examples default to OpenRouter's rolling aliases
  (`~google/gemini-flash-latest`, `~google/gemini-pro-latest`, `~anthropic/claude-haiku-latest`,
  `~openai/gpt-mini-latest`), which always point to the newest model of a family. Set the model
  variable to pin a specific model.
- **Chapter 15** treats `AGENT_TLS_TERMINATED=false` as false. The TypeScript uses
  `z.coerce.boolean()`, which reads the string `"false"` as `true` — wrong for a security-posture
  flag, so the port does not reproduce it. This is true of the print baseline (`main`, tag
  `v1.0.0-print`); the TypeScript `updates` branch fixed it on 2026-10-29
  (`z.enum(["true","false"])`), so the two agree there.
- **Chapter 17** offline output is deliberately **non-clinical**: it names no modality, offers no
  diagnosis, claims no confidence, and states in every section that no model was called. The
  zero-argument demo mode is always offline even when a key is present, so a bare `main.py` cannot
  spend money or emit model-generated medical text.
- **Chapter 16**'s `LocalSandbox` is **intentionally unhardened**, exactly as in the TypeScript
  original — it is a teaching example of what not to ship. Do not copy it into anything real.
