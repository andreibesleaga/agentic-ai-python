# Concierge Vendor

Chapter 11 — [`Agent2Agent (A2A) Protocol`](../../ch11-a2a-protocol/) · Python replica of the
TypeScript original at
[`agentic-ai-architectures/examples/ch11-a2a-protocol/concierge-vendor`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch11-a2a-protocol/concierge-vendor).

Stack: **the Python standard library** — `http.server`, `urllib.request`, `json`, `uuid`,
`threading`. Zero third-party runtime dependencies, on the offline path *and* the live one.

## Product design

See [`docs/PRODUCT.md`](./docs/PRODUCT.md) for the unified PRD / SPEC / user stories / architecture
for **concierge-vendor**.

## What it demonstrates

A minimal A2A v1.0 pair — a **Vendor** server publishing an `inventory_check` skill, and a
**Concierge** client that discovers it, sends a typed Message, and consumes the streamed Artifact.
The four A2A primitives (Agent Card, Task, Message, Artifact) are visible directly on the wire,
with no SDK in between.

The teaching point of this port is not the Python: it is that **the wire format is the contract**.
This example is byte-compatible with the TypeScript companion — both directions, verified by
running them against each other:

| Combination | Result |
| --- | --- |
| Python Vendor ← TypeScript Concierge (`tsx src/concierge.ts`) | full round trip, exit 0 |
| TypeScript Vendor ← Python Concierge (`src/concierge.py`) | full round trip, exit 0 |
| Agent Card JSON, both servers (port normalised) | **identical bytes** |
| SSE stream body, both servers (task UUID normalised) | **identical bytes** |
| `401` body, both servers | **identical bytes** |

That is what a protocol buys you, and it is why every JSON body here is serialised with
`separators=(",", ":")` — `json.dumps` defaults to `{"a": 1}`, `JSON.stringify` emits `{"a":1}`,
and the whole point is that a reader can diff the two servers' output and see nothing.

### The wire surface

```
GET  /.well-known/agent-card.json      public, unauthenticated (§11.7)
POST /a2a                              Authorization: Bearer <token>  → else 401
     ├── message/send                  one JSON-RPC response, task already completed
     └── message/stream                text/event-stream, three frames:
             data: {"kind":"status-update","taskId":…,"status":{"state":"working"}}
             data: {"kind":"artifact-update","taskId":…,"artifact":{…}}
             data: {"kind":"status-update","taskId":…,"status":{"state":"completed"}}
```

Frames are `\n\n`-delimited. The framing is the client's job, and
`concierge.read_sse_events()` is the whole of it: accumulate bytes, split on the blank line, keep
the `data:` lines, parse. It uses `read1()` rather than `read()` so frames surface as they arrive
instead of when the body ends.

### Module layout

```
src/
├── a2a_types.py   # the four primitives as TypedDicts (port of types.ts)
├── llm.py         # the LLM seam + offline-fallback invariant (port of llm.ts)
├── vendor.py      # ThreadingHTTPServer, agent card, executor, SSE (port of vendor.ts)
├── concierge.py   # discovery, JSON-RPC request, SSE framer (port of concierge.ts)
└── main.py        # one-command demo: both halves in one process
tests/
├── conftest.py                # src/ on sys.path + the port-0 Vendor fixture
├── test_types.py              # port of tests/a2a.test.ts
├── test_llm.py                # the three arms of the offline-fallback invariant
├── test_vendor.py             # the server surface: card, 401, message/send, error paths
├── test_e2e.py                # port of src/test.ts: SSE frame sequence + full round trip
└── live/test_openrouter.py    # @pytest.mark.live — opt-in real OpenRouter call
```

## Prerequisites

- **uv** — this repo's package/venv manager (root `pyproject.toml`)
- Optionally an **OpenRouter** API key for LLM-written artifact text — https://openrouter.ai/keys
  (offline runs and the whole test suite need no key)

## Run offline

No API key needed. `src/main.py` boots the Vendor on an ephemeral port, runs the Concierge against
it in the same process, and shuts down — the whole A2A round trip in one command:

```bash
uv run python examples/ch11-a2a-protocol/concierge-vendor/src/main.py
uv run python examples/ch11-a2a-protocol/concierge-vendor/src/main.py SKU-42
```

```
Vendor agent listening on http://127.0.0.1:45301
Agent Card: http://127.0.0.1:45301/.well-known/agent-card.json

Discovered Agent Card → Vendor Inventory Agent | Skill: inventory_check
Task e90018cd-3502-4e3d-ba87-beaa3eb6583a status: working
Artifact text: Stock for SKU-42: 42 units, 3-day lead time.
Artifact data: {"productId":"SKU-42","inStock":42,"leadTimeDays":3}
Task e90018cd-3502-4e3d-ba87-beaa3eb6583a status: completed

Done. Task e90018cd-3502-4e3d-ba87-beaa3eb6583a reached terminal state.
Observed states: working → completed
```

### Two terminals, as in the TypeScript original

`npm run vendor` / `npm run concierge` port to the two modules directly. This is the arrangement to
use when you want to point a *different* client at the Vendor — `curl`, the TypeScript Concierge,
or your own:

```bash
# Terminal 1  (npm run vendor)
uv run python examples/ch11-a2a-protocol/concierge-vendor/src/vendor.py
# → Vendor agent listening on http://127.0.0.1:8080

# Terminal 2  (npm run concierge SKU-42)
uv run python examples/ch11-a2a-protocol/concierge-vendor/src/concierge.py SKU-42
```

```bash
# …or drive it by hand and watch the frames arrive
curl -s http://127.0.0.1:8080/.well-known/agent-card.json
curl -s -X POST http://127.0.0.1:8080/a2a \
  -H 'content-type: application/json' -H 'authorization: Bearer dev-token' \
  -d '{"jsonrpc":"2.0","id":1,"method":"message/stream","params":{"message":
       {"messageId":"m1","role":"user","parts":[{"kind":"data","data":{"productId":"SKU-42"}}]}}}'
```

## Run live (env vars)

```bash
cp examples/ch11-a2a-protocol/concierge-vendor/.env.example \
   examples/ch11-a2a-protocol/concierge-vendor/.env
# edit .env with a real OPENROUTER_API_KEY
uv run python examples/ch11-a2a-protocol/concierge-vendor/src/main.py SKU-42
```

Only the Artifact's **text** Part changes: it is written by a model instead of by
`llm.template_summary()`. The protocol, the Task, the `data` Part and the frame sequence are
identical either way — that separation is the point of the seam.

- `VENDOR_BEARER_TOKEN` — the bearer the Concierge presents and the Vendor requires. Default
  `dev-token`. Any opaque string; both halves must agree.
- `VENDOR_PORT` — Vendor listen port. Default `8080` for `src/vendor.py`; `src/main.py` defaults to
  `0` (an OS-assigned free port) so the demo never collides with a Vendor you already have running.
- `VENDOR_BASE_URL` — read by `src/concierge.py` only; overrides
  `http://127.0.0.1:$VENDOR_PORT` when the Vendor is somewhere else.
- `OPENROUTER_API_KEY` — unset → deterministic template text, zero network calls, zero cost.
- `OPENROUTER_MODEL` — default `~anthropic/claude-haiku-latest`, the TypeScript original's default.

The default is OpenRouter's rolling alias for the newest Claude Haiku, so it keeps working when a versioned model is retired; the book prints `anthropic/claude-haiku-4.5`. Set the variable to pin a specific model.

## Test

```bash
uv run pytest examples/ch11-a2a-protocol/concierge-vendor/tests -q          # keyless, offline
uv run pytest examples/ch11-a2a-protocol/concierge-vendor/tests -m live     # opt-in, needs a key
```

39 offline tests — no key, no network, no `sleep()`. Every server test binds **port 0**, reads the
assigned port back off the socket, polls the Agent Card for readiness, and tears the server down in
a `finally` so a failing assertion still releases the port.

They cover the §11.8 acceptance criteria (Table 11-4):

- **(a)** Agent Card at `/.well-known/agent-card.json` declares `inventory_check`, `streaming`, and
  a `JSONRPC` interface, and advertises its own ephemeral port.
- **(b)** The Concierge resolves the Card via the standard discovery path before any task call.
- **(c)** The Task ID is server-generated (UUID, fresh per request) and the SSE stream carries
  exactly `working` → artifact → `completed`, asserted on the raw bytes as well as through the
  client.
- **(d)** Artifact `inventory-status` carries both a `text` Part and a structured `data` Part that
  echoes the requested `productId`.
- **(e)** `/a2a` rejects missing and wrong bearer tokens with `401 {"error":"unauthorized"}` —
  checked at the socket and surfaced through the Concierge as `message/stream failed: 401`.
- **(f)** *Python substitution for "compiles under `strict: true`":* the offline-fallback invariant,
  the JSON-RPC error paths (`-32601`, invalid JSON, 404), the `authorized()` truth table, and the
  SSE framer re-assembling frames across 1-, 3-, 7- and 4096-byte chunk boundaries.

## Simplifications vs the TypeScript version

- **`src/types.py` is `src/a2a_types.py`.** A direct port of `types.ts` would be `types.py`, but this repo puts
  each example's `src/` on `sys.path`, and a module named `types` there is unimportable: the stdlib
  `types` is already in `sys.modules` before any of our code runs, so `from types import Artifact`
  would resolve to the standard library and fail. Same contents, different filename.
- **The four primitives are `TypedDict`s, not dataclasses**, against the repo's usual
  "dataclasses at boundaries" rule. Every one of these shapes *is* a JSON object on the wire,
  including its camelCase keys (`messageId`, `protocolVersion`, `inputModes`, `taskId`). A
  dataclass would have added a snake_case layer plus a serializer — indirection between the reader
  and the deliverable, in the one example whose deliverable is the bytes. Everything that does *not*
  go on the wire (`VendorOptions`, `ConciergeOptions`, `ConciergeResult`) is a frozen dataclass.
- **`src/llm.py` calls OpenRouter through `urllib.request`, not the `openai` SDK.** The repo's LLM
  convention prefers real SDKs, but `llm.ts` uses bare `fetch` against
  `https://openrouter.ai/api/v1/chat/completions`, and the headline property of this example — zero
  runtime dependencies, every byte readable — dies the moment the live path imports an SDK. Same
  URL, same JSON body, same `max_tokens: 60`, same env vars, same model default.
- **The network call is an injected parameter** (`summarize_inventory(..., complete=…)`), and the
  Vendor takes its summariser as a `VendorOptions` field. The TypeScript version imports
  `summarizeInventory` directly. The seam is what lets all three arms of the offline-fallback
  invariant be tested with no key, no network and no monkeypatching.
- **`src/main.py` is a third entry point the TypeScript original does not have.** The two TypeScript
  scripts are ported faithfully (`src/vendor.py`, `src/concierge.py`, same env vars, same output);
  `main.py` wires them together in one process so the repo-standard
  `uv run python …/src/main.py` runs the whole round trip and exits 0.
- **Synchronous, not `async`.** `ThreadingHTTPServer` gives each request its own thread, which is
  the same concurrency the Node event loop provides here (one long-lived stream must not block the
  next request) without an `asyncio` layer over an otherwise linear example.
- **Two response-header differences, both cosmetic.** Node streams SSE with
  `connection: keep-alive` + `Transfer-Encoding: chunked`; this port sends `connection: close` and
  ends the stream by closing, which is simpler and which every HTTP client — including the
  TypeScript Concierge — handles identically. `BaseHTTPRequestHandler` also adds a `Server:` header
  Node does not. The response **bodies** are byte-identical.
- **`VendorServer.server_bind()` skips `socket.getfqdn()`.** The stdlib `HTTPServer` does a reverse
  DNS lookup at bind time purely to fill CGI's `SERVER_NAME`, which this server never emits;
  skipping it keeps an offline test run free of any name resolution.
- **`serve_forever(poll_interval=0.05)`.** The stdlib default is 0.5 s, and `shutdown()` only
  returns at a poll boundary — half a second of dead time in every test teardown.
- **The default stderr access log is silenced** (`log_message` is a no-op), matching the TypeScript
  server, which logs nothing per request.
- **`tests/test_llm.py` has no TypeScript counterpart** — `src/test.ts` checks the offline arm
  indirectly, from the artifact text. The other three test files are case-for-case ports of
  `tests/a2a.test.ts` and `src/test.ts`.
- **Acceptance criterion (f) has no direct analogue.** `tsc --noEmit` is a compile step Python does
  not have; the annotations are here and `mypy` reads them, but the fidelity bar is met by testing
  the error paths and the framer at runtime instead (see the Test section).

## What is deliberately absent

Same list as the TypeScript original, for the same reason — §11.4, §11.6 and §11.7 describe the
production posture, and this example is the minimal chassis those features layer onto:

- Signed Agent Cards (JWS), `QuerySkill()`, OIDC + PKCE.
- gRPC and REST transports (the Card advertises only `JSONRPC`).
- A persistent TaskStore, `tasks/get`, `tasks/cancel`, and push notifications
  (`pushNotifications: false`).
- Multi-tenancy headers, AP2 / UCP / ANP.

## Cross-chapter ties

| Chapter | Connection |
| --- | --- |
| Ch 10 | The team archetypes are the *topologies*; A2A is the wire they talk over. |
| Ch 12 `enterprise-telemetry` | MCP is the complementary protocol — agent-to-*tool* rather than agent-to-agent. |
| Ch 15 `compliance-proxy` | Wraps exactly this message flow with policy-as-code enforcement. |
| Ch 16 §16.7.4 | The hybrid orchestrator consumes A2A endpoints like this one. |

A real deployment must tell users they are talking to an AI system (EU AI Act, Article 50(1)).

## License

MIT — see the repository root `LICENSE`.
