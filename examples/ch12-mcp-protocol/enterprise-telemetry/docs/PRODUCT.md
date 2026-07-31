# Enterprise Telemetry MCP Server (Python) — Product Design

> Companion document for **Chapter 12 §12.9** of *Agentic AI Architectures: Multi-Agent System Patterns with TypeScript*.
> This is the **Python replica**; the TypeScript original lives at
> [`agentic-ai-architectures/examples/ch12-mcp-protocol/enterprise-telemetry`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch12-mcp-protocol/enterprise-telemetry).

## 1. Summary

A minimal Model Context Protocol (MCP) server exposing one schema-validated tool — `fetch_customer_telemetry` — over the stdio transport, using the **official `mcp` Python SDK** (`FastMCP`). The server lets a generic MCP host (Claude Desktop, Cursor, a custom orchestrator) discover the tool, call it with a validated customer ID, and receive structured telemetry as content. The companion `src/client.py` proves the round-trip without needing an external MCP host: it spawns `src/server.py` on `sys.executable`, lists tools, and calls one.

The wire contract is byte-for-byte the TypeScript original's — same tool name, same camelCase argument names, same two-part text response — so the same host configuration drives either implementation.

## 2. PRD — Product Requirements

- **Audience.** Any team that wants to make a small structured backend visible to any MCP-compliant LLM host.
- **Problem.** Each LLM host historically wires tools differently; MCP standardises tool discovery + schema + invocation so one server works across every compliant client.
- **Goals.** (a) one tool whose input schema is *derived from the Python signature*; (b) structured-content output (text + JSON); (c) stderr-only diagnostics so stdout stays clean for JSON-RPC; (d) errors returned in-band as `isError: true`; (e) a tiny client demo that spawns the server and exercises the tool.
- **Non-goals.** Multiple tools; resources / prompts (the other two MCP primitives); HTTP transport (ch16 covers Streamable HTTP); authentication.
- **Acceptance criteria (Ch12 §12.9, Table 12-4).** (a) tool registered with a schema-validated input; (b₁) invalid input returns `isError`, never raises; (b₂) happy path returns structured content with the requested customer; (c) stdout reserved for JSON-RPC, diagnostics on stderr; (d) official MCP SDK v1 with capabilities negotiated over the wire.

## 3. SPEC — Functional & Non-Functional

**Functional**

- `FastMCP(name=..., instructions=...)` declares the server; the metadata is part of capability negotiation.
- `@mcp.tool(name="fetch_customer_telemetry", description=..., structured_output=False)` registers the tool. The **input schema is the Python signature**: `customerId: Annotated[str, Field(min_length=5)]` and `includeBilling: bool = False`. FastMCP builds a pydantic model from the annotations and publishes the derived JSON Schema; the SDK validates every `tools/call` against that same schema before the handler runs. This is the Python counterpart of the manuscript's `ZodRawShape` (§12.9.4) — one declaration, used for validation *and* for the schema the host shows the LLM.
- `mcp.run(transport="stdio")` binds the server to stdin/stdout.
- The handler returns `list[TextContent]` on success (summary + JSON dump) and `CallToolResult(isError=True, content=[...])` on failure.
- Diagnostic logging via `print(..., file=sys.stderr)` only.
- `structured_output=False` suppresses the auto-derived `outputSchema`, keeping the response shape identical to the TypeScript original's two text parts.

**Non-functional**

- Python ≥ 3.11 (clean on 3.12/3.13/3.14), `from __future__ import annotations`, fully type-hinted; `ruff check` clean under `E,F,I,UP` plus `B,SIM,RET,C901`.
- Tests via `pytest` (13/13 offline). The stdio suite spawns `sys.executable src/server.py` as a subprocess, so parent and child always share one virtualenv — no `python` on `PATH` assumption.
- Optional `OPENROUTER_API_KEY` enables a live-LLM summarisation step; without it the server falls back to a deterministic template. `TELEMETRY_FAKE_NOW` pins the one clock reading.

**Out-of-scope**

- HTTP / SSE transport, multiple tools, resources/prompts, OAuth, rate-limiting.

## 4. User Stories

1. *As an LLM host, I want to discover this server's tools at runtime so that I don't hard-code anything.*
   - Given the host connects via stdio, when it issues `tools/list`, it receives one tool `fetch_customer_telemetry` with an `inputSchema` advertising `customerId: string (minLength: 5)` and `includeBilling: boolean?`.

2. *As an LLM host, I want input validation enforced server-side so that malformed model output produces a typed error rather than a side-effect.*
   - Given `customerId = "x"` (length < 5), when `tools/call` runs, the SDK rejects it against the published schema and the host receives `{ isError: true, content: [{ type: "text", text: "Input validation error: ..." }] }`. No backend call is made.
   - Given a valid `customerId` and `includeBilling: true`, when the call succeeds, the response contains two `text` parts (a natural-language summary, then the JSON-serialised data).

3. *As an operator, I want the tool to survive a flaky provider so that a network blip is not an outage.*
   - Given `OPENROUTER_API_KEY` is set but the call raises, when the tool runs, the summary silently degrades to the deterministic template and the call still succeeds.

4. *As an operator, I want stdout reserved for JSON-RPC so that diagnostic logs don't corrupt the protocol stream.*
   - Given any `print("[telemetry] ...", file=sys.stderr)` call, when stdout is captured, the diagnostic does **not** appear there — only on stderr.

## 5. Architecture

Diagrams carried over from the TypeScript original — the component boundaries and the runtime sequence are unchanged; only the SDK names differ.

**Context.**

![Context](context.png)

**Runtime — tools/list + tools/call.**

![Runtime](runtime.png)

**Components.**

![Components](components.png)

**Module layout.**

```
src/
├── data.py      # pure core: TelemetryFacts + Billing (wire shapes), the mock
│                #   backend, and resolve_now() — the only clock read
├── llm.py       # the LLM seam: template_summary() / summarize_telemetry()
│                #   (OpenRouter via the `openai` SDK, template on any failure)
├── server.py    # FastMCP server: tool registration, the handler, stdio main()
├── client.py    # spawn recipe + connect() session helper + run_demo()
└── main.py      # thin entry point: parse argv, load .env, run the demo
tests/
├── conftest.py            # puts src/ on sys.path
├── test_telemetry_tool.py # in-process: clock seam, record, template, in-band error
├── test_mcp_stdio.py      # real subprocess round-trip: criteria (a)–(d)
└── live/test_smoke.py     # @pytest.mark.live — real OpenRouter call, excluded by default
```

Dependency direction is one-way: `main → client → server → llm → data`. `data.py` imports nothing from the example; the summariser is **passed into** `build_telemetry_result` as a parameter, which is what makes the in-band-error contract testable in-process without monkeypatching.

## 6. Implementation Map

| Chapter primitive (§) | TypeScript | Python |
|---|---|---|
| MCP capability negotiation (§12.4) | `new McpServer({name, version}, {instructions})` | `FastMCP(name=..., instructions=...)` |
| Tool registration (§12.5) | `server.registerTool(name, {description, inputSchema}, handler)` | `@mcp.tool(name=..., description=..., structured_output=False)` |
| Schema-derived validation (§12.5) | `inputSchema: { customerId: z.string().min(5), … }` | `customerId: Annotated[str, Field(min_length=5)]` |
| Structured content (§12.6) | `return { content: [{type:"text",…}, {type:"text",…}] }` | `return [TextContent(...), TextContent(...)]` |
| In-band errors (§12.6) | `return { isError: true, content: [...] }` | `return CallToolResult(isError=True, content=[...])` |
| Stdio transport hygiene (§12.7) | `console.error` only | `print(..., file=sys.stderr)` only |
| Transport (§12.7) | `new StdioServerTransport()` + `server.connect()` | `mcp.run(transport="stdio")` |
| Client spawn (§12.8) | `StdioClientTransport({command:"bun", args:[…]})` | `StdioServerParameters(command=sys.executable, args=[…])` + `stdio_client()` |
| Host config (§12.8) | `"command": "bun", "args": ["…/server.ts"]` | `"command": "…/.venv/bin/python", "args": ["…/src/server.py"]` |

## 7. Summary

This is the smallest viable MCP server: one tool, one transport, one acceptance test per primitive. The pedagogical point is the **discoverable contract** — any MCP host learns this tool's schema at runtime and binds the LLM to it without code changes. Ch13's `personal-agent` consumes an MCP server from the *client* side (a sandboxed filesystem server); Ch16's `hybrid-agent` runs an MCP server over Streamable HTTP for edge-local data; Ch15's `compliance-proxy` is the policy-aware wrapper around MCP traffic.

## 8. References

- Manuscript: Ch12 §12.4 (negotiation), §12.5 (tools), §12.6 (content/errors), §12.7 (transport), §12.9 (this hands-on).
- Code: `src/server.py`, `src/client.py`, `src/data.py`, `src/llm.py`, `src/main.py`, `tests/`.
- External: MCP specification; the official `mcp` Python SDK (v1.x, `mcp.server.fastmcp` / `mcp.client.stdio`).
- Cross-chapter: Ch13 (MCP client), Ch15 (proxy), Ch16 §16.7.7 (edge MCP server).
