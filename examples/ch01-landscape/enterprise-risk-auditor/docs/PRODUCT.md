# Enterprise Risk Auditor (Python) — Product Design

> Companion document for **Chapter 1** of *Agentic AI Architectures: Multi-Agent System Patterns
> with TypeScript*, Python port. Adapted from the TypeScript original's
> [`docs/PRODUCT.md`](https://github.com/andreibesleaga/agentic-ai-architectures/blob/main/examples/ch01-landscape/enterprise-risk-auditor/docs/PRODUCT.md)
> — same product and same stage sequence, minus the Next.js frontend.

## 1. Summary

A **vendor-risk auditor** that runs four stages — research, compliance, analysis, approval gate —
over a typed `VendorRiskState`, halts for a CISO decision, and only then finalizes or rejects. The
TypeScript original expresses this as a LangGraph.js `StateGraph` mounted in a Next.js API route;
this port keeps every observable property of that graph (channel reducers, the interrupt after the
gate, the checkpoint that stops earlier stages re-running) and runs it as a CLI. The Ch1 canonical
example of the **state-graph topology with a human approval gate**.

## 2. PRD — Product Requirements

- **Audience.** Risk/compliance teams onboarding new vendors; CISOs who need an audit trail before
  approving a vendor.
- **Problem.** Vendor onboarding requires assembling security posture data, breach history,
  compliance gaps, and a risk score — usually a multi-day human task. A linear script can't model
  the conditional "halt-for-approval" step cleanly.
- **Goals.** (a) typed shared state across stages; (b) external research (page fetch + breach
  search) with an offline path; (c) an approval gate that *halts* the run until a decision is
  recorded; (d) deterministic finalisation only after explicit approval, with the expensive stages
  never re-running.
- **Non-goals.** Continuous monitoring (one-shot audit only); ML-derived risk scoring; multi-vendor
  batch; any UI.
- **Acceptance criteria.** (a) `route_approval(state)` returns `END` until `state.approved` is set;
  (b) every stage updates `VendorRiskState.status` to a value from the `Status` literal; (c) the
  `messages` channel accumulates via a concat reducer and each stage contributes exactly one
  message; (d) resuming after approval runs only `finalize`/`reject`; (e) the entire audit runs with
  no API keys, exercising all three external stages against fixtures.

## 3. SPEC — Functional & Non-Functional

**Functional**

- `VendorRiskState` (`src/state.py`): `messages, vendor_url, vendor_name, security_data,
  breach_news, compliance_gaps, risk_score, status, approved`.
- Reducers (`src/agent/graph.py` `apply_delta`): concat for `messages`, last-write for everything
  else. Stages return partial deltas only.
- Stages (`src/agent/nodes.py`): `research_node`, `compliance_node`, `analysis_node`,
  `approval_gate_node`, `finalize_node`, `reject_node`.
- Status values: `scanning | rag_check | analyzing | awaiting_approval | complete | rejected | error`.
- `route_approval(state)` returns `'finalize' | 'reject' | END` based on `state.approved`.
- Services (`src/services/`): `gather_intelligence` (Firecrawl `POST /v1/scrape` + Tavily
  `POST /search`, over `httpx`), `run_compliance_check` (four-policy baseline), and the LLM seam
  (`src/llm.py`, OpenAI `chat.completions`).

**Non-functional**

- Type-hinted throughout; `ruff` clean; Python ≥ 3.11; no LangChain, LangGraph, Tavily or Firecrawl
  package — `httpx`, `openai` and the standard library only.
- Every external call is injectable and has a fixture twin, so the default test run is keyless,
  network-free and deterministic.
- No wall-clock, no randomness, no UUIDs in any code path a test observes.

**Out-of-scope**

- Cron-style continuous monitoring; multi-tenant vendor catalogues; GRC tool integrations; the
  React dashboard and the two HTTP routes that served it.

## 4. User Stories

1. *As a security analyst, I want one command that produces a full vendor risk dossier so that I
   don't manually collate from five sources.*
   - Given a vendor URL, when the CLI runs, the pipeline walks research → compliance → analysis,
     populating `security_data`, `breach_news`, `compliance_gaps` and `risk_score`.

2. *As a CISO, I want the run to halt until I decide so that no risk verdict is finalized without my
   sign-off.*
   - Given `status == "awaiting_approval"`, the run returns with `approved is None`. Recording a
     decision and resuming proceeds to `finalize` or `reject`.

3. *As an operator, I don't want the audit re-scraped and re-scored when the CISO clicks approve.*
   - Given a checkpointed thread, when the run resumes, only the terminal stage executes — the
     earlier stages are not called again (asserted in `tests/test_graph.py`).

4. *As a developer, I want typed shared state so that stages can't silently desync on field names.*
   - Given a new stage, when it returns a partial delta, `apply_delta` merges it by the declared
     reducer and `replace()` rejects unknown field names outright.

5. *As a reader with no API keys, I want the whole thing to run anyway.*
   - Given no `OPENAI_API_KEY` / `TAVILY_API_KEY` / `FIRECRAWL_API_KEY`, when the CLI runs, the
     fetch stage renders a checked-in HTML fixture, the search stage replays canned snippets, and
     the analysis stage writes a template summary with a published scoring rule.

## 5. Architecture

```
vendor URL
   |
   v
research  --> services/auditor.py  --> Firecrawl /v1/scrape | fixtures/security_pages/<host>.html
   |                                   Tavily    /search    | fixtures/search_results.json
   v
compliance --> services/compliance.py (4-policy baseline, pure string matching)
   |
   v
analyze   --> llm.py  --> OpenAI chat.completions (gpt-4o) | template_summary()
   |
   v
approval_gate  ==> HALT. state checkpointed under a thread id.
   |
   |  update_state(thread, approved=True|False)
   v
finalize | reject   (earlier stages are NOT re-run)
```

Diagrams (context / runtime / components) live with the TypeScript original at
[`examples/ch01-landscape/enterprise-risk-auditor/docs`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch01-landscape/enterprise-risk-auditor/docs);
they are accurate for the stage sequence and the gate, and show the Next.js routes this port drops.

## 6. Implementation Map

| Chapter primitive (§) | Implementation |
|------------------------|-----------------|
| State-graph topology (Ch1 §1.6) | `src/agent/graph.py` `RiskGraph.STAGES` + `apply_delta` |
| Typed shared state | `src/state.py` `VendorRiskState` |
| Approval-gate routing | `route_approval()` returning `END` when undecided |
| Halt + resume without re-running work | `INTERRUPT_AFTER` + `CHECKPOINTS` + `update_state()` |
| Concurrency-safe message channel | concat reducer on `messages` |
| Tool/service boundary (Ch3 §3.3.2 ACI) | `src/services/` — two `httpx` clients, each with a fixture twin |
| Offline-fallback invariant (repo-wide) | `make_llm()` / `make_scraper()` / `make_searcher()` |

## 7. Summary

This project shows the **state-graph topology** Ch1 contrasts with the linear PoC
(`eco-pharma-redesigner`) and the supervisor monorepo (`customer-support`). The crucial pedagogical
move is the *halting* approval gate: the run returns to its caller mid-execution and is resumed by a
separate call, with the expensive stages checkpointed rather than repeated. Ch10 generalises
halt-and-resume as the *Hierarchical with Pause Points* archetype; Ch15's `compliance-proxy` is the
network-layer analogue. Dropping the graph framework here is itself instructive: the topology is
four ordered functions, one reducer and one saved dictionary — the framework buys ergonomics at this
size, not capability.

## 8. References

- Manuscript: Ch1 §1.6, `._File:` callouts for `lib/types.ts` + `lib/agent/graph.ts` (ported here as
  `src/state.py` + `src/agent/graph.py`).
- Code: `src/state.py`, `src/agent/{graph,nodes}.py`, `src/services/{auditor,compliance}.py`,
  `src/llm.py`, `src/main.py`.
- External: [Firecrawl](https://docs.firecrawl.dev) scrape API,
  [Tavily](https://docs.tavily.com) search API, [`openai`](https://github.com/openai/openai-python).
- Cross-chapter: Ch10 (topologies), Ch15 (governance proxy), Ch17 (LangGraph, where the framework
  actually earns its keep).
