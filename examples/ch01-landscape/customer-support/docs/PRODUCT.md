# Customer Support (Python) — Product Design

> Companion document for **Chapter 1** of *Agentic AI Architectures: Multi-Agent System Patterns
> with TypeScript*, Python port. Adapted from the TypeScript original's
> [`docs/PRODUCT.md`](https://github.com/andreibesleaga/agentic-ai-architectures/blob/main/examples/ch01-landscape/customer-support/docs/PRODUCT.md)
> — same product, same supervisor/worker topology, deliberately smaller surface: this port keeps the
> routing layer and drops the delivery stack (see the README's *Simplifications* section).

## 1. Summary

An enterprise customer-support agent with an **explicit supervisor / worker topology**: a supervisor
triages every inbound message and delegates it to exactly one specialist — `billing`, `technical` or
`triage` (the generalist) — with the handoff recorded as a typed decision carrying its own
justification. The chapter cites this project as the canonical example of the hierarchical
"supervisor + specialists" pattern that Ch10 returns to as the textbook supervisor archetype.

Where the TypeScript original delivers that topology as a pnpm monorepo behind a Next.js chat UI, this
port delivers it as a six-module CLI of ~480 code lines: no framework, no graph library, no database,
no server. The
topology is the product here; everything else was scenery.

## 2. PRD — Product Requirements

- **Audience.** A support-operations team running tier-1 ticketing on agents, escalating to human
  specialists for complex or money-involving cases.
- **Problem.** Generic chat agents miss organisational context — the policies, the routing rules, the
  customer's order history — and bespoke routing logic decays into a hand-maintained switch statement.
- **Goals.** (a) a *supervisor* that classifies every inbound and delegates to one specialist;
  (b) specialists whose facts come from tools and whose decisions come from code; (c) an explicit,
  inspectable handoff contract; (d) irreversible money movement flagged for a human;
  (e) the whole system runnable, and fully testable, with no API key.
- **Non-goals.** Replacing the support team; CRM integration (this project stops at the routing
  layer); persistence; a chat UI; voice; multi-turn conversation state.
- **Acceptance criteria.** (a) every message reaches a specialist in one hop, including one that
  matches no rule; (b) the transcript names the domain, the confidence, the decider and the reason;
  (c) a refund never resolves inside the agent — it ends `pending manager approval`;
  (d) with no API key the full run and the full test suite still pass, deterministically.

## 3. SPEC — Functional & Non-Functional

**Functional**

- `Supervisor.route(message) -> RouteDecision` — asks the model first (`TRIAGE_SYSTEM_PROMPT`),
  accepts the answer only if it names a registered worker, and otherwise falls back to
  `route_by_keywords()`.
- `route_by_keywords(message) -> RouteDecision` — scores `ROUTING_KEYWORDS`, most votes wins, ties
  break toward the first row, no match routes to `DEFAULT_DOMAIN` (`triage`).
- `Supervisor.handle(client_id, message) -> Transcript` — routes, dispatches, records.
- Three workers satisfying the `Worker` protocol (`domain`, `name`, `system_prompt`, `handle()`):
  `BillingWorker`, `TechnicalWorker`, `TriageWorker`.
- Two tools over the in-memory fixture, ported from the TypeScript MCP server:
  `lookup_orders(client_id)` (`lookup_order`) and `check_refund_eligibility(order_id)`.
- `Transcript.lines() -> list[str]` — the printable, assertable record of one turn.

**Non-functional**

- Type-hinted throughout; `ruff` clean (E, F, I, UP, plus B/SIM/RET/C901); Python ≥ 3.11.
- Zero keys required for the default path; one optional key (`OPENROUTER_API_KEY`) for the live path.
- Deterministic: no clock, no randomness, no network on the offline path — which is why the
  end-to-end transcript can be asserted line for line.
- Never crashes on provider failure: a failed or unusable model call degrades to the deterministic
  path rather than propagating.

**Out-of-scope**

- Persistence, HTTP, streaming, generative UI, MCP transport, multi-turn state, tracing, deployment.

## 4. User Stories

1. *As a customer, I want to be routed to the right specialist so that I never get a wrong answer from
   a generic agent.*
   - Given an inbound message, when the supervisor classifies it, it dispatches to the matching
     specialist — or to the generalist when nothing matches, never to nobody.

2. *As a support engineer, I want explicit handoff contracts so that I can debug why a ticket landed
   where it did.*
   - Given a transcript, every route line carries the domain, the confidence, the decider
     (`llm`/`keywords`) and the reason (`matched refund, order`).

3. *As an operator, I want approvals before any irreversible action so that the agent never refunds a
   customer without a human signing off.*
   - Given an eligible refund, when the billing specialist finishes, the reply carries
     `requires_human_approval` and the transcript ends `resolution: pending manager approval`.

4. *As a reader of the book, I want to run the example immediately.*
   - Given a fresh clone with no API key and no network, when `src/main.py` runs, the full supervisor
     flow executes offline and exits 0.

## 5. Architecture

Flat and one-directional — `main` wires, `supervisor` decides, `workers` act, `orders` and `llm` are
the two adapters at the edges. Nothing inner imports anything outer; no module both holds policy and
performs I/O.

```
                    argv / stdin
                         │
                    src/main.py ── builds ──▶ make_llm()  ──▶ src/llm.py
                         │                                    (OpenRouterLlm | OfflineLlm)
                         ▼
                  src/supervisor.py ──── route ────▶ src/routing.py
                    Supervisor                       ROUTING_KEYWORDS (data)
                    Transcript                       route_by_keywords()
                         │
                      dispatch
                         ▼
                   src/workers.py ──── tools ────▶ src/orders.py
        BillingWorker · TechnicalWorker            ORDERS fixture dict
        TriageWorker                               lookup_orders()
                         │                         check_refund_eligibility()
                         ▼
                  Transcript.lines() ──▶ stdout
```

Diagrams for the original product (context / runtime / components, naming the Next.js + MCP stack)
live with the TypeScript version at
[`examples/ch01-landscape/customer-support/docs`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch01-landscape/customer-support/docs).

## 6. Implementation Map

| Chapter primitive (§) | Implementation |
|------------------------|-----------------|
| Hierarchical team / supervisor archetype (Ch1 §1.6, Ch10 §10.1) | `src/supervisor.py` |
| Routing as data, not control flow | `ROUTING_KEYWORDS` in `src/routing.py` |
| Explicit handoff contract | `RouteDecision(domain, confidence, summary, source)` |
| Specialist agents with system prompts | `src/workers.py` — three classes, one `Worker` protocol |
| Tool use over a data source (Ch12 preview) | `lookup_orders`, `check_refund_eligibility` |
| Human-in-the-loop flag (Ch6 preview) | `WorkerReply.requires_human_approval` |
| Offline-fallback invariant (repo-wide) | `src/llm.py` `make_llm()` / `complete() -> str \| None` |

## 7. Why it matters

The TypeScript original is the largest and most production-shaped Ch1 example — and that is exactly
why the Python port is the smallest. Read side by side they make the chapter's point twice: the
monorepo, the graph library, the MCP transport and the generative UI are *choices layered on top of*
a supervisor topology, not the topology itself. Ch10 returns to this shape with more workers and real
delegation policies; Ch12 restores the MCP tool layer; Ch15 could put a governance proxy in front of
it; Ch17 shows what the graph library buys once the workload needs interrupts and resume.

## 8. References

- Manuscript: Ch1 §1.6 (the three Ch1 projects), Ch10 §10.1 (supervisor archetype).
- Code: `src/supervisor.py`, `src/routing.py`, `src/workers.py`, `src/orders.py`, `src/llm.py`,
  `src/main.py`.
- TypeScript original: `packages/use-cases/src/supervisor/`, `packages/use-cases/src/workers/`,
  `packages/infrastructure/src/{mcp-server,database,llm}/`.
- External: [`openai`](https://github.com/openai/openai-python) SDK against
  [OpenRouter](https://openrouter.ai).
- Cross-chapter: Ch3 (patterns sampler), Ch10 (topologies), Ch12 (MCP), Ch17 (LangGraph).
