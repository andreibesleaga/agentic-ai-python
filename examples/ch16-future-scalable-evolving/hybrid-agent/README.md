# Hybrid Agent (Python)

Chapter 16 — [`Future: Scalable, Self-Evolving`](../../ch16-future-scalable-evolving/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch16-future-scalable-evolving/hybrid-agent`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch16-future-scalable-evolving/hybrid-agent).

Ch16 §16.7 hands-on — the simplest hybrid agentic architecture. A **cloud LLM**
(OpenRouter) reasons, a **sandbox** executes generated commands, and a
**localized MCP server** over SQLite serves the data, so the model never
touches the file system directly. The orchestrator itself is the ~70-line
§16.7.4 skeleton; everything else is the substrate that makes it run.

## Product design

See [`docs/PRODUCT.md`](./docs/PRODUCT.md) for the unified PRD / SPEC / user stories / architecture.

## What it demonstrates

- **The hybrid split.** One loop, three collaborators, each doing one job:
  `LlmClient` plans, `McpClient` fetches typed data, `AgentSandbox` executes.
  All three arrive through `HybridContext`, so the loop is pure control flow
  and the whole example tests without a network.
- **A typed plan boundary.** `Plan` / `Step` are the pydantic translation of
  the manuscript's Zod schemas, field for field. Every LLM response goes
  through `safe_parse_plan`; a malformed proposal is rejected into the trace
  (`{"rejected": "schema"}`) and the loop iterates. Nothing unvalidated ever
  reaches the sandbox or the MCP server.
- **Three guards, one reflection.** `MAX_ITER`, `TOKEN_BUDGET` and the schema
  reject bound the run; on exhaustion `write_reflection()` appends a JSON line
  to the §6.4 Experience Buffer (`reflections.jsonl`) so the next run has
  something to learn from.
- **Standardised communication.** Tool calls go through MCP on **Streamable
  HTTP**, using the official `mcp` Python SDK on both ends. The orchestrator
  never makes an ad-hoc HTTP request.
- **The LLM seam.** `make_llm()` returns the real OpenRouter client when
  `OPENROUTER_API_KEY` is set and a deterministic planner otherwise — *and*
  when a live call raises. A flaky provider can never break the loop.

### ⚠️ `LocalSandbox` is intentionally unhardened — do not ship it

The book calls this out deliberately, and so does
[`src/sandbox.py`](./src/sandbox.py): `LocalSandbox` runs the model's command
**through the host shell**, as the user who started the process, with the
host's network, environment and file system. The only things it changes are
the working directory (a throwaway temp dir) and a wall-clock timeout. A model
that emits `rm -rf ~` gets exactly what it asked for.

It exists so the demo runs on any laptop with no cluster, and it is in the
book as a worked example of *what not to ship*. The isolation story of §16.7
is a pod per execution; because the orchestrator only ever sees the
`AgentSandbox` protocol, swapping the real thing in is one constructor call.
`tests/test_sandbox.py` pins this behaviour honestly rather than papering over
it.

## Module layout

```
src/
├── schemas.py      # Plan + Step + safe_parse_plan — the §16.7.4 typed boundary
├── config.py       # Config.from_env(): caps, model id, endpoints — read once, passed down
├── sandbox.py      # AgentSandbox protocol + LocalSandbox (unhardened, on purpose)
├── mcp_client.py   # HttpMcpClient — official mcp SDK over Streamable HTTP
├── llm.py          # OpenRouterLlm + OfflineLlm + make_llm() — the LLM seam
├── reflection.py   # write_reflection() — append-only JSONL (§6.4 hook)
├── orchestrator.py # run_hybrid_agent(goal, ctx) — the §16.7.4 loop
├── seed.py         # seeds 50 synthetic orders into SQLite (stdlib sqlite3), idempotent
├── mcp_server.py   # FastMCP server: query_orders over Streamable HTTP
└── main.py         # thin entry point: build collaborators, run, print
tests/
├── conftest.py           # puts src/ on sys.path
├── fakes.py              # FakeLlm + FakeSandbox + FakeMcpClient
├── test_schemas.py       # Plan / Step parsing
├── test_orchestrator.py  # happy paths + budget cap + iteration cap + schema reject
├── test_reflection.py    # JSONL append-only invariant
├── test_sandbox.py       # LocalSandbox: cwd jail, timeout, failures-as-values, no isolation
├── test_mcp_server.py    # real subprocess + real client over Streamable HTTP
└── live/test_smoke.py    # @pytest.mark.live — real OpenRouter, excluded by default
```

## Run offline

No environment variables needed — this is the default.

```bash
uv run python examples/ch16-future-scalable-evolving/hybrid-agent/src/main.py
uv run python examples/ch16-future-scalable-evolving/hybrid-agent/src/main.py "list orders and echo done"
```

Keyless, the planner is deterministic: one `query_orders` tool step plus one
sandboxed `echo done`, so a single run exercises both dispatch arms. With no
MCP server running, the tool step comes back as
`{"error": "ConnectError: ..."}` in the trace and the run still completes —
the client degrades rather than aborting.

To see real rows, start the MCP server in another shell first:

```bash
uv run python examples/ch16-future-scalable-evolving/hybrid-agent/src/mcp_server.py
# [mcp] seeded 50 orders
# [mcp] listening on http://127.0.0.1:8080/mcp
```

```
--- result ---
{
  "ok": true,
  "trace": [
    {
      "tool": "query_orders",
      "args": { "customerId": "00000000-0000-0000-0000-000000000001", "limit": 3 },
      "result": {
        "content": [
          {
            "type": "text",
            "text": "{\"rows\": [{\"id\": \"ord-0000\", \"status\": \"pending\", \"total\": 10.0}, ...]}"
          }
        ],
        "isError": false
      }
    },
    { "exec": "echo done", "result": { "stdout": "done\n", "stderr": "", "exit_code": 0, "tokens_used": 0 } }
  ],
  "iterations": 1,
  "total_tokens": 29,
  "reason": null
}
```

The database is seeded on first start into the example's own `data/local.db`
(50 synthetic orders across 3 fixed customer UUIDs). Seeding is idempotent;
you can also run it on its own:

```bash
uv run python examples/ch16-future-scalable-evolving/hybrid-agent/src/seed.py
```

## Run live (env vars)

```bash
cp examples/ch16-future-scalable-evolving/hybrid-agent/.env.example \
   examples/ch16-future-scalable-evolving/hybrid-agent/.env
$EDITOR examples/ch16-future-scalable-evolving/hybrid-agent/.env   # set OPENROUTER_API_KEY
uv run python examples/ch16-future-scalable-evolving/hybrid-agent/src/main.py
```

| Variable | Required | Effect |
|---|---|---|
| `OPENROUTER_API_KEY` | no | The plan is generated by a model. Unset → the deterministic planner in `src/llm.py`. |
| `OPENROUTER_MODEL` | no | Overrides the default model, `~google/gemini-flash-latest`. |
| `MCP_ENDPOINT` | no | Where the Streamable-HTTP MCP server is reachable. Default `http://127.0.0.1:8080/mcp`. |
| `TOKEN_BUDGET` | no | Hard token budget for the loop. Default `20000`; an unparseable or zero value falls back to it. |
| `MAX_ITER` | no | Hard iteration cap. Default `5`, same clamping. |
| `REFLECTIONS_PATH` | no | Where the §6.4 Experience Buffer is appended. Default `./reflections.jsonl`. |
| `MCP_HOST` / `MCP_PORT` | no | Where `src/mcp_server.py` binds. Default `127.0.0.1:8080`. |
| `MCP_DB_DIR` | no | Where the SQLite file lives. Default the example's own `data/`. |

The defaults are OpenRouter's rolling aliases, which always point to the newest model of a family; the book prints `google/gemini-2.5-flash` and `google/gemini-2.5-pro`, which OpenRouter stopped serving in December 2026. Set the variable to pin a specific model.

## Run with a local model (Ollama)

A free model on your own machine can stand in for OpenRouter. Install [Ollama](https://ollama.com). The address must use https, or plain http to this machine only; any other address is refused, because the API key goes with every request. Then:

```bash
ollama pull gemma3:4b
export OPENROUTER_BASE_URL=http://localhost:11434/v1
export OPENROUTER_API_KEY=ollama      # any non-empty value; Ollama ignores it
export OPENROUTER_MODEL=gemma3:4b
uv run python examples/ch16-future-scalable-evolving/hybrid-agent/src/main.py
```

Start the MCP server first, as in the offline section above (`src/mcp_server.py`); the tool step needs it.

A 4 B model is slower and less reliable than a hosted one. In the recorded run, the model planned only the tool call and left out the second step the offline planner adds. A failed model call here falls back to the offline plan, so check the token count in the result to see that the model was used. The full record is in [`results/local-model-2026-12-19.md`](../../../results/local-model-2026-12-19.md), and the offline test `tests/test_base_url.py` checks that the variable is read and that the default is unchanged. Live runs are not part of the test suite.

## Test

```bash
# offline, deterministic, keyless (this is what CI runs)
uv run pytest examples/ch16-future-scalable-evolving/hybrid-agent/tests -q

# live smoke test (one real OpenRouter call + a real MCP server) - requires a key
OPENROUTER_API_KEY=sk-or-... uv run pytest -m live \
    examples/ch16-future-scalable-evolving/hybrid-agent/tests/live -q
```

The four TypeScript suites are ported case for case:

- **`test_schemas.py`** — a typed tool step and an exec step parse; an unknown
  `kind`, an empty `steps`, a non-list `steps` and entirely malformed input all
  fail.
- **`test_orchestrator.py`** — a `tool` step reaches MCP and not the sandbox; an
  `exec` step reaches the sandbox and not MCP; `budget-exhausted` and
  `iteration-cap` each stop the loop *and* leave exactly one reflection line;
  a schema reject is captured in the trace and the loop recovers on the next
  iteration. One case is new: a step whose shape contradicts its own `kind`
  (a `tool` step with no tool name) executes nothing at all.
- **`test_reflection.py`** — one valid JSON line per call, append-only across
  calls, `at` a round-tripping ISO-8601 string. The clock is injected, so the
  timestamp assertion is exact rather than approximate.
- **`test_mcp_server.py`** — the real server as a subprocess on an **ephemeral
  port**, driven by the real `HttpMcpClient` over Streamable HTTP: a known
  customer returns 1–3 projected rows; a non-UUID `customerId` and an
  out-of-range `limit` come back in-band as `isError: true`; an unknown
  customer returns an empty row set; the seed landed in `tmp_path`, never the
  repo tree; an unreachable endpoint becomes an error value. Readiness is a TCP
  poll that bails out early if the child died — never a `sleep()` — and
  teardown lives in a `finally`, so the subprocess dies on the failure path too.

`test_sandbox.py` has no TypeScript counterpart to port (the original's sandbox
suite pins the `KubernetesSandbox` host-shell-escape fix, and that
implementation is out of scope here), so it pins what `LocalSandbox` actually
promises instead: stdout capture, failures as values, the cwd jail that `close()`
removes, the timeout — and the fact that the shell is unhardened. Its commands
run `sys.executable`, never a shell utility that might be missing on the host.

## Simplifications vs the TypeScript version

- **The whole Kubernetes tier is excluded.** Gone:
  `KubernetesSandbox` (the `kubectl exec` shim), `infra/Dockerfile` +
  `infra/mcp.Dockerfile`, `infra/k8s/*.yaml` (SandboxTemplate / SandboxWarmPool
  / RBAC / fallback Deployment), `scripts/e2e/*` and `bin/kind`, and
  `tests/e2e/k8s-sandbox.test.ts`. `LocalSandbox` is the only implementation,
  and the `K8S_SANDBOX` environment variable no longer exists. The three test
  tiers (offline / live API / full E2E) therefore become two.
- **`sandbox.shell.exec({command})` flattens to `sandbox.exec(command)`.** The
  nested `shell` namespace comes from the `@agent-infra/sandbox` SDK shape; with
  only one implementation left it carries no information.
- **`asyncio` stops at the MCP client.** The TypeScript orchestrator is `async`
  throughout. Here only the MCP SDK is async, so the single `asyncio.run()`
  bridge lives in `mcp_client.py` and everything else — loop, sandbox,
  reflection — stays synchronous and readable. A fresh event loop per call
  matches the original's fresh client + transport per call.
- **Transport failures are values, not exceptions.** `HttpMcpClient.call_tool`
  returns `{"error": "..."}` when the server is unreachable, where the
  TypeScript client lets the error propagate. That is what lets the keyless
  offline run finish and show the failure honestly in the trace.
- **Tool results are dumped to plain JSON.** `call_tool` returns
  `CallToolResult.model_dump(mode="json")` rather than the SDK object, so the
  trace stays serialisable for `reflections.jsonl`.
- **`FastMCP(stateless_http=True)` replaces the hand-rolled `node:http` server.**
  The TypeScript version builds a fresh `McpServer` + `StreamableHTTPServerTransport`
  per request behind its own request handler; `stateless_http=True` is the
  SDK-supported equivalent, so the ~90 lines of manual body parsing, 405/400/500
  JSON-RPC error shaping and `res.on("close")` teardown disappear.
- **The MCP server binds `127.0.0.1` and serves `/mcp`.** The original binds
  `0.0.0.0` (it had to be reachable inside a cluster) at the request root. With
  the cluster gone, loopback is the right default — it also keeps the SDK's DNS
  rebinding protection on — and `/mcp` is the SDK's default path, so
  `MCP_ENDPOINT` now carries it.
- **The tool keeps camelCase argument names.** `query_orders({customerId, limit})`
  matches the TypeScript server's wire contract (and ch12's Python port), even
  though the surrounding Python is snake_case: FastMCP publishes the parameter
  names as the JSON fields of `inputSchema`.
- **A SQLite connection per tool call**, instead of one long-lived `bun:sqlite`
  handle. The server runs tool bodies on a worker thread and SQLite connections
  are not shareable across threads; opening per call is both correct and shorter.
- **`mcp-server/{server,seed}.ts` becomes `src/mcp_server.py` + `src/seed.py`.**
  The repo convention puts every importable module under `src/`, which is also
  what lets the test suite import them with no packaging step.
- **The seeded `created_at` is a fixed UTC date**, `2026-01-01` plus the row
  index. The original uses `new Date(2026, 0, 1 + i)`, which is local-time and
  so machine-dependent; the rows here are byte-identical everywhere.
- **`config.py` exposes `Config.from_env()` instead of module-level constants
  read at import.** The environment is read once, in `main()`, and passed down —
  which is why no test in this example monkeypatches anything.
- **The reflection clock is injectable.** `write_reflection(..., now=...)`
  defaults to `datetime.now(UTC)` for the CLI and is pinned in tests.
- **`getApiKey()` no longer throws.** The TypeScript CLI refuses to start
  without a key; the Python port applies the repo-wide offline-fallback
  invariant instead — no key, or a live call that raises, both yield the same
  deterministic plan.
- **`elapsed: N ms` is dropped from the CLI output.** Wall-clock output makes
  the run non-reproducible; a `mode:` line (`live` / `offline`) took its place.
- **No `screenshot.png`.** The architecture diagrams
  (`context`, `runtime`, `components`) are carried over from the TypeScript
  original unchanged; a Python terminal capture has not been taken.
