# Concierge / Vendor — A2A Product Design

> Companion document for **Chapter 11 §11.8** of *Agentic AI Architectures: Multi-Agent System Patterns with TypeScript* — Python replica of the TypeScript original at [`agentic-ai-architectures/examples/ch11-a2a-protocol/concierge-vendor`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch11-a2a-protocol/concierge-vendor). The project's [`../README.md`](../README.md) carries the run/test instructions, the wire-format reference and the full list of deviations from the TypeScript version; this PRODUCT.md is the unified product view.

## 1. Summary

A minimal A2A v1.0 client/server pair — a Vendor server publishing an `inventory_check` skill via Agent Card + JSON-RPC + SSE, and a Concierge client that resolves the Vendor's Agent Card, sends a typed Message, and consumes the streamed Artifact. Implemented with the **Python standard library only** (`http.server`, `urllib.request`, `json`, `uuid`, `threading`) as a deliberate dependency-free port of the same protocol shape the `@a2a-js/sdk` provides in the manuscript snippet — and of the same wire bytes the TypeScript companion emits.

The load-bearing property is *interoperability, not implementation*: the TypeScript Concierge can be pointed at this Python Vendor, and this Python Concierge at the TypeScript Vendor, with no change to either. Two implementations, one contract — which is the entire argument for having a protocol.

## 2. PRD — Product Requirements

- **Audience.** Two agent teams that need to interoperate across organisations without sharing code, a runtime, or an SDK.
- **Problem.** Bespoke RPC contracts couple agent teams to each other's source; switching SDKs — or languages — becomes a rewrite. A2A standardises the wire format so any two compliant agents can talk.
- **Goals.** (a) implement the four A2A primitives — Agent Card, Task, Message, Artifact; (b) JSON-RPC 2.0 over HTTP for control; (c) SSE for streamed responses; (d) zero third-party dependencies so a reader can read every byte; (e) byte-level fidelity with the TypeScript companion, so cross-language interop is demonstrable rather than asserted.
- **Non-goals.** Authentication beyond bearer tokens (production needs proper OAuth); persistence beyond the per-request task ID; full A2A spec coverage (push notifications are advertised as `false`).
- **Acceptance criteria.** (a) `GET /.well-known/agent-card.json` returns a v1.0-compliant Agent Card declaring `inventory_check`; (b) a Concierge message produces both an `inventory-status` Artifact and a terminal `status-update {state:"completed"}` event; (c) Message and Artifact carry `text` and `data` Parts; (d) `/a2a` rejects a missing or wrong bearer token with HTTP 401; (e) *Python addition:* the whole suite passes with no API key, no network and no `sleep()`.

## 3. SPEC — Functional & Non-Functional

**Functional**

- `src/vendor.py` — `ThreadingHTTPServer` + one `BaseHTTPRequestHandler`: `GET /.well-known/agent-card.json` (public), `POST /a2a` (bearer-gated JSON-RPC 2.0, methods `message/send` and `message/stream`).
- Skills: one `inventory_check` skill with `inputModes: ["text"]`, `outputModes: ["text","data"]`.
- `src/concierge.py` — `run_concierge(options)`: fetch the Agent Card, select the `JSONRPC` interface, send `message/stream`, frame the SSE byte stream, return the structured `data` Part.
- `src/llm.py` — the LLM seam: `summarize_inventory(facts)` narrates the deterministic facts via OpenRouter when a key is present, and returns `template_summary(facts)` in every other case.
- Hand-typed protocol shapes in `src/a2a_types.py`: `AgentCard, Artifact, DataPart, TextPart, JsonRpcRequest, JsonRpcResponse, StreamEvent, Skill, AgentInterface, Task, TaskStatus`.

**Non-functional**

- Zero third-party runtime dependencies — including on the live LLM path, which speaks HTTP to OpenRouter through `urllib.request` exactly as `llm.ts` speaks it through `fetch`.
- Every JSON body is serialised with `separators=(",", ":")`, so the bytes match `JSON.stringify` character for character.
- Bearer auth: `Authorization: Bearer <token>` on `/a2a`; the discovery route stays public by design (§11.7 — you cannot require a credential to learn how to obtain one).
- Determinism: the inventory facts are constants, the summariser is injectable, the test suite binds port 0 and polls for readiness rather than sleeping, and the only randomness is the protocol-mandated task/message UUIDs (never asserted on by value).

**Out-of-scope**

- Persistent TaskStore (the SDK provides `InMemoryTaskStore`; this port doesn't); push notifications (`pushNotifications: false`); production-grade auth; signed Agent Cards (JWS); `QuerySkill()`; gRPC and REST transports; multi-tenancy headers; AP2 / UCP / ANP.

## 4. User Stories

1. *As a Concierge service, I want to discover a Vendor's capabilities at runtime so that I don't hard-code anything beyond the base URL.*
   - Given the Vendor exposes `/.well-known/agent-card.json`, when the Concierge calls `fetch_agent_card(base_url)`, it returns an `AgentCard` listing `inventory_check`, and the Concierge refuses to proceed if that skill or a `JSONRPC` interface is absent.

2. *As a Concierge service, I want a structured `data` Part in the response so that I can route the result programmatically.*
   - Given the Vendor processes an `inventory_check`, when the SSE stream emits `artifact-update`, the Artifact contains both a human-readable `text` Part and a `data` Part with `{productId, inStock, leadTimeDays}`.

3. *As a Vendor, I want every task to terminate with a single `status-update {state:"completed"}` so that clients can deterministically stop reading the SSE stream.*
   - Given a successful `inventory_check`, when the executor finishes, the stream's frames are exactly `status-update(working)` → `artifact-update` → `status-update(completed)`, all carrying the same server-generated task UUID.

4. *As a Vendor, I want unauthenticated task calls rejected before any work happens.*
   - Given a `POST /a2a` with a missing or wrong bearer token, when the handler runs, it answers `401 {"error":"unauthorized"}` without parsing the body, calling the executor, or generating a task ID.

5. *As a developer, I want to read every byte of the implementation so that nothing depends on opaque SDK behaviour.*
   - Given the example runs, when the reader inspects it, no import outside the Python standard library appears anywhere in `src/` — on the offline path or the live one.

6. *As a developer, I want the example to work with no API key.*
   - Given `OPENROUTER_API_KEY` is unset — or set but failing — when the executor narrates the facts, `src/llm.py` returns the deterministic template and the protocol round trip completes unchanged.

## 5. Architecture

**Context.**

![Context](context.png)

**Runtime — Concierge → Vendor via JSON-RPC + SSE.**

![Runtime](runtime.png)

**Components.**

![Components](components.png)

The Python port keeps the TypeScript module split 1:1 — the diagrams above describe both codebases:

```
src/
├── a2a_types.py   # the four primitives as TypedDicts (types.ts)
├── llm.py         # the LLM seam + offline-fallback invariant (llm.ts)
├── vendor.py      # ThreadingHTTPServer, agent card, executor, SSE (vendor.ts)
├── concierge.py   # discovery, JSON-RPC request, SSE framer (concierge.ts)
└── main.py        # one-command demo: boots both halves in one process
```

Dependency direction is one-way: `a2a_types` ← `llm` ← `vendor` / `concierge` ← `main`. Nothing imports upward, and neither `vendor` nor `concierge` imports the other — the only thing they share is the wire.

## 6. Implementation Map

| Chapter primitive (§) | Implementation |
|------------------------|-----------------|
| Agent Card (§11.3) | `build_agent_card()` in `src/vendor.py`, served at `/.well-known/agent-card.json` |
| Task lifecycle (§11.4) | Server-generated `uuid4` per `/a2a` POST, echoed in every SSE frame |
| Message + Parts (§11.5) | `TextPart` / `DataPart` TypedDicts in `src/a2a_types.py` |
| Artifact (§11.5) | `run_inventory_executor()` builds it; the `artifact-update` frame carries it |
| JSON-RPC transport (§11.6) | `A2AHandler._handle_post()` in `src/vendor.py` |
| SSE streaming (§11.6) | `A2AHandler._write_sse()` (server) and `read_sse_events()` (client) |
| Skill discovery (§11.7) | `fetch_agent_card()` in `src/concierge.py`, before any task call |
| Authentication (§11.4) | `authorized()` in `src/vendor.py` — bearer on `/a2a`, public on discovery |
| Transport negotiation (§11.6) | The Card's `additionalInterfaces`; the Concierge selects `transport == "JSONRPC"` |

## 7. Summary

This project is a **dependency-free reference port** of A2A v1.0, in a second language. The manuscript shows the same protocol shape using `@a2a-js/sdk` + Express for educational compactness; the TypeScript companion shows it on `node:http`; this one shows it on `http.server`. All three expose identical wire shapes, which is the point: the protocol contract is the load-bearing thing, not the SDK or the runtime. Ch12's MCP project is the complementary protocol for agent-to-tool; Ch10's team archetypes describe the *topologies* this protocol carries; Ch15's `compliance-proxy` wraps the message flow with policy enforcement.

## 8. References

- Manuscript: Ch11 §11.3 (Agent Card), §11.5 (Parts), §11.6 (transport), §11.7 (discovery), §11.8 (this hands-on).
- Code: `src/vendor.py`, `src/concierge.py`, `src/a2a_types.py`, `src/llm.py`, `src/main.py`.
- TypeScript original: `src/vendor.ts`, `src/concierge.ts`, `src/types.ts`, `src/llm.ts`, `src/test.ts`.
- External: A2A v1.0 spec; `@a2a-js/sdk` (the SDK-based path the manuscript snippet uses).
- Cross-chapter: Ch12 (MCP), Ch10 (topologies), Ch15 (governance proxy), Ch16 §16.7.4 (hybrid orchestrator consuming A2A).
