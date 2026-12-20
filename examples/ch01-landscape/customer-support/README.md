# Customer Support (Python)

Chapter 1 — [`The Agentic AI Landscape`](../) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch01-landscape/customer-support`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch01-landscape/customer-support).

Stack: **`openai`** (pointed at OpenRouter, exactly as the TypeScript original does) — already in the
repo root `pyproject.toml`. Zero new dependencies.

The TypeScript original is a 7.1k-LOC pnpm + Turborepo monorepo: Next.js 15, CopilotKit widgets,
LangGraph.js, an MCP server over SQLite, Docker. **This port is a six-module CLI of ~480 code lines**,
and that is the whole point — see [Simplifications](#simplifications-vs-the-typescript-version).

## What it demonstrates

The **supervisor pattern**, with nothing else in the frame:

```
customer message
      │
      ▼
  Supervisor ── route ──▶ the model (a key is set)          ─┐
      │                   the keyword table (no key,         ├─▶ one Domain
      │                   a failed call, an unusable answer) ─┘
      ▼
 ┌────────────┬──────────────┬──────────────┐
 │  billing   │  technical   │   triage     │  three plain classes,
 │ Specialist │  Specialist  │  Specialist  │  one system prompt each
 └────────────┴──────────────┴──────────────┘
        │            │
        └── order-lookup tool ──▶ in-memory fixture dict (the TS SQLite rows)
                     │
                     ▼
                 transcript
```

Three ideas a reader should leave with:

1. **A supervisor is a classifier plus a dispatch table.** No graph library is needed to show that,
   so there is none here — `Supervisor.route()` is eight lines and `Supervisor.handle()` is six.
   *(Deliberately no LangGraph: Chapter 17's `AgenticMedicalImagingHelper` is where this repo
   showcases LangGraph's Python port, on a workload where interrupts, checkpoints and resume earn
   it.)*
2. **The routing table is data.** `ROUTING_KEYWORDS` in `src/routing.py` maps each domain to the
   substrings that vote for it; the domain with the most votes wins, ties break toward the first row,
   and an unmatched message goes to the generalist. Adding a domain is a data edit, not an `elif`.
3. **Tools decide, the model only phrases.** A worker gets its facts from tools
   (`lookup_orders`, `check_refund_eligibility`), takes its decisions in code (eligibility, repair vs
   replace, whether a human must approve), and asks the model only to word the reply. So the offline
   run and the live run take *the same* decisions and make *the same* tool calls — which is what
   makes a full transcript assertable in a keyless test.

`RouteDecision` carries not just where the ticket went but *why* (`summary`) and *who decided*
(`source`), so a mis-route is debuggable from the printed transcript alone.

See [`docs/PRODUCT.md`](./docs/PRODUCT.md) for the PRD / SPEC / user stories / architecture.

## Module layout

```
src/
├── routing.py      # Domain, RouteDecision, the keyword table, the triage system prompt
├── orders.py       # the order fixture dict + the two tools ported from the MCP server
├── workers.py      # the three specialists, their system prompts and their templated replies
├── supervisor.py   # Supervisor + Transcript - the classifier and the dispatch table
├── llm.py          # the OpenRouter seam: OpenRouterLlm (live) | OfflineLlm, make_llm()
└── main.py         # thin CLI: parse, wire, print
tests/
├── conftest.py         # puts src/ on sys.path for import-without-install
├── test_routing.py     # every row of the keyword table + the table's invariants
├── test_orders.py      # the tools: hit, miss, eligibility rule
├── test_workers.py     # the three specialists, their tool calls, and the phrasing rule
├── test_supervisor.py  # LLM routing with an injected fake + the end-to-end transcript
├── test_llm.py         # the seam: key-driven selection, never-crash fallback
├── test_main.py        # the CLI wiring
└── live/test_smoke.py  # @pytest.mark.live - real OpenRouter calls, excluded by default
```

## Run offline

This is the default — no key, no network, no cost:

```bash
uv run python examples/ch01-landscape/customer-support/src/main.py
```

```
mode: offline (keyword router)

Customer (CLT-001): I want a refund for my last order

[Supervisor] route: billing (confidence 0.80, via keywords - matched refund, order)
[Supervisor] I'll connect you to our Billing specialist...
[Billing Specialist] tool lookup_orders(client_id='CLT-001') -> 3 order(s)
[Billing Specialist] tool check_refund_eligibility(order_id=15) -> Order delivered — eligible for full refund
[Billing Specialist] Your refund of $49.99 for order #15 is pending manager approval.
[Billing Specialist] action: Identified order #15
[Billing Specialist] action: Eligibility: Yes
[Billing Specialist] action: Pending manager approval
[Supervisor] resolution: pending manager approval
```

The message comes from argv or stdin, and the customer from `--client-id`:

```bash
uv run python examples/ch01-landscape/customer-support/src/main.py "My laptop screen is cracked"
uv run python examples/ch01-landscape/customer-support/src/main.py --client-id CLT-002
echo "what does my warranty cover?" | uv run python examples/ch01-landscape/customer-support/src/main.py
```

Customers `CLT-001` … `CLT-010` exist in the fixture; `CLT-002`'s most recent order was returned, so
it exercises the refused-refund path, and an unknown client exercises the tool-miss path.

## Run live (env vars)

```bash
cp examples/ch01-landscape/customer-support/.env.example \
   examples/ch01-landscape/customer-support/.env
$EDITOR examples/ch01-landscape/customer-support/.env   # set OPENROUTER_API_KEY
uv run python examples/ch01-landscape/customer-support/src/main.py "my tablet won't turn on"
```

| Variable | Purpose | Offline default |
| -------- | ------- | --------------- |
| `OPENROUTER_API_KEY` | OpenRouter key ([openrouter.ai](https://openrouter.ai), the free tier is enough). Its presence is what flips the run live. | unset → keyword router + templated replies |
| `OPENROUTER_MODEL` | Overrides the model id. | `openrouter/auto` (the TypeScript original's `freeModel`) |

Live changes two things and only two: the supervisor asks the model to classify the message, and each
specialist asks it to word the reply. If a live call fails — expired key, no network, quota — both
degrade to the **same** keyword route and the **same** templated reply instead of crashing, and a
model answer that does not name a routable domain is discarded the same way. Both invariants are
tested (`test_a_failing_live_call_returns_none_instead_of_raising`,
`test_an_unusable_answer_falls_back_to_the_keyword_table`).

## Test

```bash
# offline, deterministic, no key needed (this is what CI runs)
uv run pytest examples/ch01-landscape/customer-support/tests -q

# live smoke tests (real OpenRouter calls) - requires a key
OPENROUTER_API_KEY=... uv run pytest -m live \
    examples/ch01-landscape/customer-support/tests/live -q
```

103 offline tests. `test_routing.py` parametrises **every keyword in the table** and carries the four
`triage.test.ts` cases; `test_supervisor.py` translates `supervisor-graph.test.ts` (routing, reaching
a specialist, completing) and asserts one full transcript line for line; `test_workers.py` translates
`billing.workflow.test.ts`, `hardware.workflow.test.ts` and `faq.workflow.test.ts`.

## Simplifications vs the TypeScript version

This example is a **redesign**, not a transliteration — the only one in the Python port that drops its
original's delivery stack wholesale. The chapter's teaching point is the supervisor/worker *topology*;
in TypeScript that topology is ~300 lines inside a 7.1k-LOC product, and everything else is the stack
it is delivered on. So the stack goes.

**Dropped outright**

- **The pnpm + Turborepo monorepo** (`apps/`, five `packages/`, `turbo.json`, the workspace protocol).
  The Clean-Architecture layering it enforces is a Chapter 15 lesson; here it would be five packages
  wrapping six functions. The port is a flat six-module CLI — the house rule is to mirror the
  original's architecture, and this original's structure exists to serve a build tool rather than the
  lesson.
- **The Next.js 15 front-end** — `apps/web`, the App Router, the four API routes
  (`chat`/`approve`/`approvals`/`health`). No front-end is ported anywhere in this repo.
- **CopilotKit + the AG-UI protocol over SSE** — `ChatWidget`, `AgentIndicator`, `ManagerPanel` and
  the four generative-UI widgets (`RefundApprovalCard`, `WarrantyStatusCard`, `AppointmentScheduler`,
  `ReplacementShippingForm`). The workers' `TEXT_MESSAGE_*` / `TOOL_CALL_*` event stream becomes the
  printed transcript: `Transcript.lines()` carries the same information as a list of strings, and
  unlike an SSE stream it can be asserted with `==`.
- **The MCP server and its nine SQLite tools** (`better-sqlite3`, stdio transport, `db:seed`). MCP is
  Chapter 12's subject and is taught there properly with the official `mcp` Python SDK; keeping it
  here would mean a reader's first agent example spawns a subprocess before it says anything about
  supervisors.
- **SQLite persistence** — `schema.sql`'s six tables become one frozen dict of the 16 `orders` rows in
  `src/orders.py`, denormalised to carry the SKU and product name the SQL JOIN used to add. Nothing is
  written back, so there is no state to reset between runs and no fixture teardown in the tests.
- **Docker / Docker Compose / Railway / Azure AI Foundry / LangSmith tracing.** Deployment and
  observability surfaces, not Chapter 1 content.
- **LangGraph.js** — the `StateGraph`, its `Annotation.Root` state, the conditional edges and the
  `MemorySaver` checkpointer become a plain class. A stated teaching choice, not an oversight: at
  Chapter 1 the graph library obscures the pattern, and Chapter 17 is where the Python port showcases
  LangGraph on a workload that actually needs it.

**Reshaped (and why)**

- **Four workers became three.** TypeScript routes to `hardware` / `billing` / `scheduling` / `faq`;
  this port uses `triage` / `billing` / `technical`. So `hardware` + `scheduling` fold into
  **technical** (the device fault *and* the technician visit that follows one — the TS scheduling
  worker only ever booked visits for hardware faults), and `faq` becomes **triage**, the generalist
  that answers coverage questions and catches anything unclassifiable; it also inherits the TS graph's
  default edge, which sent unrouted tickets to the FAQ worker. Prompts, reply wording, `actionsTaken`
  strings and the eligibility reasons are ported from the originals; the triage system prompt is the
  TS one with its domain list re-pointed.
- **Structured output → one validated word.** TS triage returns a zod-validated
  `{ domain, confidence, summary }`. Here the model answers with a domain name and the answer is
  accepted only if the supervisor actually has a worker registered for it — the same validation
  boundary, one less API surface, and a fake that is a plain string. `confidence` therefore comes from
  the routing rule (`0.5 + 0.15 per matched keyword`, capped at `0.95`) or is a fixed `0.9` on the LLM
  path, rather than a number the model invented about itself.
- **The LLM's job shrank.** TypeScript makes four to six model calls per ticket (triage, extract
  device info, diagnose, identify order, summarise coverage). Here it is called at most twice — route,
  then phrase — because everything in between is now a rule a reader can check: `identify_device()`
  scores the customer's products against the message (the TS "extract device SKU" step),
  `recommended_action()` decides repair vs replace from a term list, and eligibility is
  `status == "delivered"`, verbatim from the MCP tool.
- **Warranties, claims and appointments are gone**, so the hardware worker's warranty check
  (`isWarrantyValid`, which reads `new Date()`) and the claim state machine are not ported — a
  wall-clock dependency would break this repo's determinism rule, and the approval workflow it feeds
  is Chapter 6 material. What survives is the *flag*: a refund sets `requires_human_approval` and the
  transcript ends `resolution: pending manager approval` instead of `resolved`. The
  `getWarrantyCoverage` blurbs survive verbatim as the triage worker's answer, and the four
  `get_available_slots` times survive as `TECHNICIAN_SLOTS`.
- **The seam is one method.** `llm.gateway.ts` exposes `generateText` + `generateObject`;
  `src/llm.py` exposes `complete(system, user) -> str | None`, where `None` means "no usable answer"
  and covers no-key, failed-call and empty-response with one branch at every call site. The Vercel AI
  SDK has no Python equivalent, so the live path uses the official `openai` SDK against
  `https://openrouter.ai/api/v1` — same wire protocol, same `openrouter/auto` model, same attribution
  headers.
- **Dependency injection instead of module mocking.** The TS tests `vi.mock` the gateway; here the LLM
  and the order fixture are constructor parameters, so no test patches a module. The offline mode is a
  consequence of that seam — the TypeScript original has no offline mode at all.
- **69 TS unit tests + 5 Docker E2E files → 103 offline tests + 2 live smoke tests.** The E2E suite
  tested HTTP, SSE framing and concurrency, none of which exist here; its golden paths are covered by
  the end-to-end transcript test instead.

## Cross-chapter ties

| Chapter | Connection |
| ------- | ---------- |
| Ch 3 §3.3 | `patterns-sampler` shows this same supervisor pattern in one page, beside seven siblings. |
| Ch 10 | The topologies chapter returns to this project as the textbook supervisor archetype. |
| Ch 12 | Where the MCP server dropped here is taught properly, with the official Python SDK. |
| Ch 17 | Where LangGraph — deliberately absent here — earns its keep. |

A real deployment must tell users they are talking to an AI system (EU AI Act, Article 50(1)).

## License

MIT — see [LICENSE](../../../LICENSE).
