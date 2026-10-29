# Enterprise Risk Auditor (Python)

Chapter 1 — [`The Agentic AI Landscape`](../) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch01-landscape/enterprise-risk-auditor`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch01-landscape/enterprise-risk-auditor).

Stack: **`httpx`** (Tavily + Firecrawl over plain HTTP) + **`openai`** — both already in the repo
root `pyproject.toml`. Zero new dependencies; no LangGraph, no vendor SDKs.

## What it demonstrates

An autonomous vendor-risk audit that stops and waits for a human before anything is finalized:

```
vendor URL
  -> research      (Firecrawl scrapes <vendor>/security ; Tavily searches for breaches)
  -> compliance    (four-policy internal baseline; string matching, extendable to policy RAG)
  -> analysis      (LLM scores the vendor 0-100 and justifies it)
  -> approval gate (HALT - state checkpointed, nothing written)
  -> CISO decides  -> finalize | reject   (earlier stages are NOT re-run)
```

Three things are worth watching:

1. **Typed shared state.** One `VendorRiskState` travels the whole pipeline. Every stage returns
   *only its delta*; a single reducer merges it (`messages` concatenates, everything else is
   last-write). A stage that returned the accumulated history instead would duplicate it
   quadratically — there is a test locking that down, ported from the TypeScript suite.
2. **A gate that actually halts.** The run *returns* at `awaiting_approval` with the score posted
   and `approved is None`. Recording the decision and resuming continues from the checkpoint, so the
   scrape, the search and the LLM call never happen twice. That is the difference between a real
   human-in-the-loop and an `if` statement.
3. **Every external call has a fixture twin.** Search, fetch and summary each pick a live client or
   an offline one on their own key, independently — and a live call that raises degrades to the same
   fixture instead of killing the audit.

See [`docs/PRODUCT.md`](./docs/PRODUCT.md) for the PRD / SPEC / user stories / architecture.

## Module layout

Mirrors the TypeScript `lib/` split, one file at a time:

```
src/
├── state.py            # <- lib/types.ts    VendorRiskState, Message, Status
├── llm.py              #                    the LLM seam: OpenAiLlm | TemplateLlm
├── agent/
│   ├── nodes.py        # <- lib/agent/nodes.ts   one function per stage, delta-only returns
│   └── graph.py        # <- lib/agent/graph.ts   stage order, reducer, halt, checkpoint, resume
├── services/
│   ├── auditor.py      # <- lib/services/auditor.ts     Firecrawl + Tavily over httpx, + fixture twins
│   └── compliance.py   # <- lib/services/compliance.ts  the four-policy baseline
└── main.py             # <- app/api/{agent,approve}/route.ts, collapsed into one CLI
fixtures/
├── search_results.json # canned Tavily snippets, keyed by host
└── security_pages/
    ├── acme.com.html                  # fails all four policies, and has breach coverage
    └── northwind-secure.example.html  # clears the baseline
tests/
├── conftest.py, test_compliance.py, test_auditor.py, test_llm.py,
├── test_nodes.py, test_graph.py, test_pipeline.py
└── live/test_smoke.py  # @pytest.mark.live - one real call per stage, excluded by default
```

## Run offline

This is the default — no keys, no network, no cost:

```bash
uv run python examples/ch01-landscape/enterprise-risk-auditor/src/main.py
```

```
Auditing https://acme.com
  mode: offline (fixtures + template)

  [human] Begin vendor risk audit for: https://acme.com
  [ai] Collected security artifacts for acme.com.
  [ai] Identified 4 policy deviation(s).
  [ai] Risk Score: 93/100. 4 unmet baseline control(s): ...
  [ai] Audit complete. Risk Score: 93/100. Awaiting CISO approval to finalize report.

  status: awaiting_approval  |  risk score: 93/100
  compliance gaps: 4

CISO decision: APPROVE
  [ai] CISO approved. Final vendor risk report generated.

Final status: complete  |  risk score: 93/100
```

Options:

```bash
# the contrast case: a vendor that clears the whole baseline (score 20, zero gaps)
... /src/main.py --vendor-url https://northwind-secure.example

# take the other branch out of the gate
... /src/main.py --decision reject

# dump the final VendorRiskState as JSON
... /src/main.py --json
```

Any vendor without a checked-in fixture gets `No security docs found.` — the same string the
TypeScript version falls back to when Firecrawl returns nothing — and therefore all four gaps.

## Run live (env vars)

```bash
cp examples/ch01-landscape/enterprise-risk-auditor/.env.example \
   examples/ch01-landscape/enterprise-risk-auditor/.env
$EDITOR examples/ch01-landscape/enterprise-risk-auditor/.env
uv run python examples/ch01-landscape/enterprise-risk-auditor/src/main.py \
    --vendor-url https://your-vendor.example
```

| Variable | Stage | Offline default |
| -------- | ----- | --------------- |
| `OPENAI_API_KEY` | analysis — `chat.completions` risk summary | template summary (base 20 + 12/gap + 25 if breach coverage) |
| `TAVILY_API_KEY` | research — `POST https://api.tavily.com/search` | `fixtures/search_results.json` |
| `FIRECRAWL_API_KEY` | research — `POST https://api.firecrawl.dev/v1/scrape` | `fixtures/security_pages/<host>.html`, rendered locally |
| `OPENAI_MODEL` | optional model override | `gpt-4o` (the TypeScript original's model) |

The three keys are independent: set only one and only that stage goes live.

## Test

```bash
# offline, deterministic, no key needed (this is what CI runs)
uv run pytest examples/ch01-landscape/enterprise-risk-auditor/tests -q

# live smoke tests (one real call per stage; each skips unless its own key is set)
OPENAI_API_KEY=... TAVILY_API_KEY=... FIRECRAWL_API_KEY=... \
    uv run pytest -m live examples/ch01-landscape/enterprise-risk-auditor/tests/live -q
```

87 offline tests. The four TypeScript suites are all ported —
`compliance.test.ts` → `test_compliance.py`, `auditor.test.ts` → `test_auditor.py`,
`nodes.test.ts` → `test_nodes.py`, `graph.test.ts` → `test_graph.py` — plus `test_llm.py` for the
seam and `test_pipeline.py` for the end-to-end audit and the CLI. All three external stages run for
real (against fixtures) in the keyless suite; none of them is stubbed away.

## Simplifications vs the TypeScript version

- **The Next.js app is not ported** (repo-wide rule: no frontends). `app/page.tsx`, the Tailwind
  setup, `Dockerfile` and `railway.toml` are gone. The two API routes — `POST /api/agent` to start
  the audit and `POST /api/approve` to resume it — become two calls inside `src/main.py`, which
  makes the halting gate easier to see, not harder.
- **No LangGraph.** `lib/agent/graph.ts` builds a `StateGraph` with declared channels,
  `interruptAfter: ['approval_gate']` and a `MemorySaver`. `src/agent/graph.py` reimplements exactly
  those observable properties in ~60 lines: an ordered stage tuple, one `apply_delta` reducer, an
  interrupt list, a module-level checkpoint dict, and `update_state()` + `invoke(None)` to resume.
  The Python `langgraph` package exists and is a repo dependency — it is used in Ch17, where a
  fan-out/fan-in graph actually needs it. At four sequential stages, the framework would hide the
  lesson. (This follows §6 of the port plan, which specifies a sequential CLI pipeline here.)
- **No Tavily/Firecrawl SDKs.** Both APIs are called directly with `httpx`
  (`POST /search` with `{"query", "search_depth": "advanced"}`; `POST /v1/scrape` with
  `{"url", "formats": ["markdown"]}`, bearer auth on both). Same endpoints, same parameters, one
  fewer dependency — and the tests can drive the real request-building code through an
  `httpx.MockTransport`.
- **`lib/types.ts` becomes `src/state.py`.** A module named `types.py` on `sys.path` would shadow
  the standard library's `types`. LangChain's `BaseMessage` becomes a two-field `Message`
  dataclass; nothing else from LangChain was used.
- **Services are injected, not imported-and-mocked.** The TypeScript tests use
  `vi.mock('../lib/services/...')`; here every stage takes a `Services` bundle, so tests pass stubs
  and nothing is patched. Same seams, less machinery.
- **Offline fallbacks added** (the TypeScript original requires all three keys to run at all):
  local HTML fixtures for the fetch stage with a ~40-line HTML→markdown renderer standing in for
  Firecrawl's, canned search snippets for the search stage, and a template risk summary. The
  template's score comes from a rule printed in its own output (`base 20 + 12/gap + 25 if breach
  coverage`) — a deliberately transparent demo stand-in, and **not** a risk model.
- **Thread ids are fixed, not UUIDs.** The TS route calls `randomUUID()` per request; the CLI uses
  the constant `"cli-audit"` so runs are byte-reproducible (the repo's determinism rule).
- **Statuses** keep the TypeScript enum from `lib/types.ts` (`rag_check`, `awaiting_approval`, …).
  The original's `docs/PRODUCT.md` lists a slightly different set — the code is the source of truth,
  and the code was ported.
- **Fixture vendors are fictional** (`acme.com`, `northwind-secure.example`). The TS README suggests
  typing `https://stripe.com` into the UI; shipping a canned "risk score" for a real, named company
  would be irresponsible in a book example, so the offline vendors are invented.
- **Architecture diagrams** are not duplicated here; `docs/PRODUCT.md` links to the TypeScript
  original's `docs/`.

## Cross-chapter ties

| Chapter | Connection |
| ------- | ---------- |
| Ch 3 §3.3.2 ACI | `src/services/` is the tool boundary in its simplest form — two typed callables. |
| Ch 10 | Generalises halt-and-resume as the *Hierarchical with Pause Points* archetype. |
| Ch 15 `compliance-proxy` | The network-layer analogue of this policy gate. |
| Ch 17 `AgenticMedicalImagingHelper` | Where a real graph framework (LangGraph) earns its keep. |

## License

MIT — see [LICENSE](../../../LICENSE).
