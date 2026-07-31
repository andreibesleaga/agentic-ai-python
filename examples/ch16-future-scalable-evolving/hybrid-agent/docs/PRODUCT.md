# Hybrid Agent — Product Design (Python port)

> Companion document for **Chapter 16 §16.7** of *Agentic AI Architectures:
> Multi-Agent System Patterns with TypeScript* (Besleaga, Wiley). This is the
> Python replica's product view; the TypeScript original's PRODUCT.md is the
> source. The repo `README.md` carries the run/test instructions and the
> explicit list of simplifications.

## 1. Summary

The simplest hybrid agentic architecture: a **cloud LLM** (OpenRouter) for
reasoning, a **sandbox** for code execution, and a **localized MCP server**
over SQLite for data access — the agent never touches the underlying file
system directly. The orchestrator is a ~70-line port of the manuscript
skeleton; the rest of the example is the substrate that makes it run (the
sandbox seam, the MCP client, the SQLite-backed MCP server, and two test
tiers).

The port keeps the original's architecture and drops one tier: **the
Kubernetes substrate is out of scope**, so `LocalSandbox` is the only sandbox
implementation and the E2E tier does not exist.

## 2. PRD (from manuscript §16.7.1)

| Field | Specification |
|---|---|
| **Goal** | A hybrid agent that reasons in the cloud, executes generated code in a sandbox, and pulls localized data through an MCP server — without the agent ever touching the underlying file system directly. |
| **Users** | A single autonomous loop running locally on Python 3.11+. |
| **Inputs** | A user goal in natural language and a typed tool catalog (the MCP server's published surface). |
| **Outputs** | A typed `HybridResult` with the executed steps, their outputs, and an audit trail. |
| **Non-goals** | Multi-region deployment, GPU autoscaling, full A2A federation. Those build on this chassis but are out of scope for the simplest example. |
| **Acceptance** | (a) Every code execution happens inside the sandbox, not in the orchestrator process. (b) Every tool call passes through MCP. (c) An iteration cap and a token budget are enforced. (d) On exhaustion, the system writes a reflection to the §6.4 Experience Buffer and exits. |

**Port-specific acceptance.** (e) The suite is green with no API key, no
network beyond loopback, and no Docker. (f) The offline run is deterministic:
no wall clock and no randomness in any assertion.

## 3. SPEC — Functional & Non-Functional

**Functional**

- `run_hybrid_agent(goal, ctx)` (`src/orchestrator.py`) — the §16.7.4 skeleton.
- Typed plan contracts (`src/schemas.py`), pydantic mirrors of the Zod
  originals: `Step = {kind: "tool"|"exec", tool?, args?, command?}`,
  `Plan = {steps: list[Step], min_length=1}`, plus `safe_parse_plan()` as the
  value-returning `safeParse` boundary.
- `AgentSandbox` protocol (`src/sandbox.py`) with one implementation,
  `LocalSandbox` — `subprocess.run` with a timeout and a cwd jail.
- `McpClient` protocol (`src/mcp_client.py`) with `HttpMcpClient`, the official
  `mcp` SDK over Streamable HTTP.
- MCP edge server (`src/mcp_server.py`) — SQLite-backed, one validated tool,
  `query_orders({customerId: uuid, limit: int 1..50})`, served with
  `transport="streamable-http"` and `stateless_http=True`.
- Seeder (`src/seed.py`) — 50 synthetic orders over 3 fixed customer UUIDs,
  idempotent, stdlib `sqlite3`.
- Reflection write on exhaustion (`src/reflection.py`) — append one JSON line
  to `REFLECTIONS_PATH`.

**Non-functional**

- Python 3.11+, typed throughout, `ruff` clean; no dependency outside the
  repo-root set (`openai`, `mcp`, `pydantic`) plus the stdlib.
- Two test tiers: offline (default, keyless, hermetic) and live API
  (`-m live`). The TypeScript original's third tier — real Docker images on a
  real `kind` cluster — has no counterpart here.
- **The sandbox provides no isolation.** `LocalSandbox` runs the command
  through the host shell with the caller's own privileges. This is deliberate
  and is called out in the source, the README and the tests: it is the book's
  worked example of what *not* to ship. The isolation story of §16.7 is a pod
  per execution, which the `AgentSandbox` protocol keeps one constructor away.

**Out-of-scope**

- The Kubernetes substrate: `KubernetesSandbox`, the two Dockerfiles, the
  `infra/k8s/` manifests (SandboxTemplate / SandboxWarmPool / RBAC / fallback),
  `scripts/e2e/*`, `bin/kind`, and the `tests/e2e/k8s-*` suite.
- Multi-region deployment; observability backends (Ch14 wraps this);
  compliance proxy (Ch15).

## 4. User Stories

1. *As an agent author, I want the model's shell commands to go through one
   seam, so that swapping in real isolation is a constructor change rather
   than a rewrite.*
   - Given a `step.kind == "exec"`, when execution dispatches, the command goes
     to `ctx.sandbox.exec()` and never to the orchestrator process itself.

2. *As an agent author, I want localized data access via MCP, so the cloud
   model never reads my private data directly.*
   - Given a `step.kind == "tool"` naming `query_orders`, when the orchestrator
     routes, the MCP server performs the SQLite read and projects three
     columns; the model only ever sees structured results.

3. *As a finance lead, I want token and iteration caps, so runaway agents don't
   burn unbounded budget.*
   - Given `TOKEN_BUDGET` and `MAX_ITER`, when either cap is hit, the loop
     stops, appends a reflection to `REFLECTIONS_PATH`, and returns
     `HybridResult(ok=False, reason=...)`.

4. *As a reader following along, I want the example to run and pass with no API
   key and no cluster, so I can study the loop before I provision anything.*
   - Given no `OPENROUTER_API_KEY`, when `main.py` runs, the deterministic
     planner produces one tool step and one exec step, and the process exits 0.

5. *As a reviewer, I want the unsafe part labelled, so nobody copies it into
   production by accident.*
   - Given `src/sandbox.py`, when a reader opens it, the first thing they read
     is why `LocalSandbox` must not be shipped.

## 5. Architecture

```
                  ┌─────────────────────────────┐
   user goal ───▶│    Orchestrator (Python)    │
                  │ run_hybrid_agent(goal, ctx) │
                  └──┬──────────┬──────────┬────┘
                     │          │          │
              propose│      tool│      exec│
                     ▼          ▼          ▼
              ┌───────────┐ ┌────────┐ ┌──────────────────────┐
              │ OpenRouter│ │  MCP   │ │ AgentSandbox protocol│
              │  (openai  │ │ server │ │ └─ LocalSandbox      │
              │   SDK)    │ │ SQLite │ │    (subprocess.run,  │
              │  Gemini   │ │ orders │ │     cwd jail +       │
              │   Flash   │ │        │ │     timeout — NOT    │
              │     ▲     │ │        │ │     isolated)        │
              │  OfflineLlm│ └────────┘ └──────────────────────┘
              │  (keyless) │
              └───────────┘

  Exhaustion path:
    iteration-cap OR budget-exhausted
       └──▶ write_reflection() → ./reflections.jsonl   (§6.4 Experience Buffer)
```

**Context.**

![Context](context.png)

**Runtime — plan / tool / exec loop with budget + reflection.**

![Runtime](runtime.png)

**Components.**

![Components](components.png)

> The three diagrams are carried over from the TypeScript original. Read the
> Kubernetes elements in them as the production target this port stops short
> of, not as code in this directory.

**Dependency direction.** `main.py` → `config` + the three adapters
(`llm`, `mcp_client`, `sandbox`) → `orchestrator` → `schemas` / `reflection`.
The orchestrator depends only on protocols, never on a concrete adapter, so
the entire loop is exercised in-process by `tests/fakes.py`. Nothing below
`main.py` reads `os.environ`, and no test monkeypatches a module attribute.

## 6. Implementation Map

| Chapter primitive (§) | Implementation |
|---|---|
| Hybrid scalability (§16.7) | Cloud LLM + sandbox + MCP composition in `src/orchestrator.py` |
| Typed plan schema (§16.7.4) | `src/schemas.py` — `Plan` / `Step` / `safe_parse_plan` |
| Orchestrator skeleton (§16.7.4) | `run_hybrid_agent()` + `HybridContext` + `HybridResult` |
| Sandboxed execution (§16.7.5) | `src/sandbox.py` — `AgentSandbox` protocol + `LocalSandbox` |
| Localized MCP server (§16.7.7) | `src/mcp_server.py` (`query_orders`) + `src/seed.py` (SQLite) |
| Reflection on exhaustion (§16.4 / §6.4) | `src/reflection.py` + `REFLECTIONS_PATH` |
| Multi-stage Dockerfile (§16.7.5) | *excluded from this port* |
| Kubernetes manifests (§16.7.6) | *excluded from this port* |

## 7. Summary

This is the **forward-looking integration chapter**: every primitive from the
earlier chapters returns here — Ch4's loop, Ch6's reflection, Ch12's MCP, Ch3's
typed contracts — composed across cloud and edge. The Python port is faithful
to the manuscript skeleton and to the substrate needed to actually run it,
minus the cluster tier. Ch14 layers OTel on top; Ch15 layers a compliance proxy
in front; Ch9 distributes this across an actor mesh.

## 8. References

- Manuscript: Ch16 §16.7 (hybrid hands-on), §16.7.1 (PRD), §16.7.4
  (orchestrator skeleton), §16.7.5 (execution), §16.7.7 (MCP server).
- Code: `src/{orchestrator,sandbox,mcp_client,llm,reflection,schemas,config,seed,mcp_server,main}.py`;
  `tests/` (offline + live).
- TypeScript original:
  `agentic-ai-architectures/examples/ch16-future-scalable-evolving/hybrid-agent`.
- External: OpenRouter (via the `openai` SDK), the official `mcp` Python SDK,
  stdlib `sqlite3`.
- Cross-chapter: Ch4 (loop), Ch6 (reflection), Ch12 (MCP — the sibling
  `enterprise-telemetry` example), Ch14 (observability), Ch15 (compliance
  proxy), Ch9 (mesh scaling).
