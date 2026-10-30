# Local Multi-Modal Personal Agent — Product Design (Python)

> Companion document for **Chapter 13 §13.10** of *Agentic AI Architectures: Multi-Agent System
> Patterns with TypeScript*. This is the Python replica of
> `agentic-ai-architectures/examples/ch13-advanced-agentic/personal-agent/docs/PRODUCT.md` —
> same product design, Python stack (`anthropic` + `mcp` + optional `python-telegram-bot`).

## 1. Summary

The simplest local personal agent that exhibits every Ch13 primitive: a **multi-channel**
orchestrator (CLI + Telegram) feeding a **multi-modal** Anthropic vision model, with an
**MCP-bridged filesystem** sandbox bound to `AGENT_HOME`, a **DM-pairing gate** that blocks
un-approved senders, **per-run budget** caps (tokens / iterations / wall-clock), and
**OTel-shaped span emission** on stderr. Offline-friendly: without an API key the orchestrator
runs a scripted two-turn stub, so tests and demos work with no credentials — while still
spawning a real MCP server subprocess and reading real files through it.

About 900 lines of code across twelve `src/` modules (1,527 counting comments and blank
lines); `orchestrator.py` is ~155 lines of code.

## 2. PRD — Product Requirements

- **Audience.** A developer building a personal-use agent that runs locally on their machine
  and accepts input from chat plus terminal.
- **Problem.** Personal agents need defence in depth — filesystem sandboxing, sender approval,
  runtime budgets, tracing — without becoming a multi-process distributed system.
- **Goals.** (a) an MCP filesystem sandbox that refuses paths outside `AGENT_HOME`;
  (b) a pairing-approval gate per sender; (c) a typed `Budget` that terminates runaway loops
  with `budget_exceeded`; (d) OTel-shaped spans on every state transition; (e) offline-runnable
  tests and demos.
- **Non-goals.** A production telemetry backend (Ch14); multi-tenancy; a web channel.
- **Acceptance criteria.** (a) the MCP server rejects out-of-`AGENT_HOME` paths *before* the
  orchestrator sees any bytes; (b) un-paired senders never spend LLM tokens; (c) at 100% budget
  the orchestrator returns `AgentFailure(reason="budget_exceeded")`; (d) every transition emits
  one JSON span line on stderr; (e) the whole suite passes with no `ANTHROPIC_API_KEY`, no
  network and no Docker.

## 3. SPEC — Functional & Non-Functional

**Functional**

- `run(msg, deps) -> AgentResult` — the orchestrator state machine:
  `pairing.check → llm.call → (tool_use ↻ llm.call) | end_turn | budget_exceeded`.
- Channels: `channel_cli.py` (line-oriented REPL) and `channel_telegram.py`
  (`python-telegram-bot` long polling, optional extra, lazily imported).
- `fs_mcp.py` — a FastMCP stdio server exposing `read_text_file` and `list_directory`,
  every path passed through `resolve_in_sandbox(root, path)` first.
- `fs_client.py` — spawns that server on `sys.executable` with the workspace root as argv and
  the SDK's default environment allowlist (no secrets reach the child).
- `pairing.py` — a JSON allowlist plus pending codes; `pair_cli.py` is the operator front end
  (`list | approve | approve-code | revoke`).
- `budget.py` — `Budget` with `BudgetReason ∈ {tokens, iterations, wallclock}`.
- `telemetry.py` — `Telemetry.span(name, attrs, fn)` writing JSON lines to stderr.

**Non-functional**

- Python ≥ 3.11, `from __future__ import annotations`, modern typing; `ruff` (E, F, I, UP,
  C901, B, SIM, RET; line length 100) clean.
- No network at test time; live tests are marked `@pytest.mark.live` and deselected by the
  repo's default marker filter.
- Determinism: no wall clock and no randomness in logic or assertions. `Budget` and `Telemetry`
  take an injectable clock; `PairingManager` takes an injectable code generator. The MCP suite
  spawns into `tmp_path` and uses the `initialize()` handshake as its readiness signal — no
  sleeps, no fixed ports.
- Contracts are dataclasses at every boundary: `ChannelMessage`, `Span`, `Usage`,
  `AgentOk | AgentFailure`, and the LLM content-block union.

**Out-of-scope**

- A real OTel exporter (Ch14); a web channel; a multi-user pairing store.

## 4. User Stories

1. *As a user, I want the agent to refuse paths outside its sandbox, so a clever prompt cannot
   exfiltrate my home directory.*
   - Given a model request to `read_text_file("/etc/passwd")` — or `"../secrets"`, or a symlink
     inside the workspace that points at `/etc` — when the MCP server receives it, the read
     never happens and the model gets refusal text instead of bytes.
2. *As a user, I want to approve every new sender, so strangers cannot burn my LLM tokens.*
   - Given a Telegram message from an un-paired `from_id`, when the orchestrator runs, no LLM
     call and no filesystem read occur; the reply tells the operator which `pair_cli.py`
     command to run.
3. *As a user, I want runaway loops to terminate, so I never get a surprise bill.*
   - Given a budget of 50 000 tokens / 6 iterations / 30 s, when any cap is hit, the
     orchestrator stops and returns `budget_exceeded` with which cap it was.
4. *As a developer, I want offline tests, so CI needs no credentials.*
   - Given no `ANTHROPIC_API_KEY`, when the suite runs, the scripted client produces the same
     two-turn trace every time and all tests pass.
5. *As a developer, I want the agent to survive a provider outage.*
   - Given a key that is present but rejected, when a call raises, the run still completes on
     the deterministic script and the provider's error text never reaches the user.

## 5. Architecture

**Context.** One process on the developer's machine. Three things sit outside it: the Anthropic
Messages API (only when a key is set), the Telegram Bot API (only when a token is set), and the
MCP filesystem server — which is a child process of this one, sandboxed to `AGENT_HOME`.

```
   Telegram user ──┐                                    ┌── Anthropic Messages API
                   ├─► personal-agent (one process) ────┤
   local terminal ─┘            │                       └── (only if ANTHROPIC_API_KEY)
                                │ stdio (MCP)
                                ▼
                       fs_mcp.py subprocess ──► AGENT_HOME/ only
```

**Runtime — the orchestrator state machine.**

```
ChannelMessage ─► pairing.check ─► (rejected) pairing_required
                       │
                       ▼ (approved)
                  llm.call ────────────────► result (ok)
                       │ (tool_use)
                       ▼
            tool.read_text_file (MCP) ────► back to llm.call
                       │
                       ▼ (sandbox reject / budget exhaust)
                is_error tool_result / budget_exceeded
```

Each arrow is one `telemetry.span(...)` call, so Ch14's swap to a real OTel SDK touches one
module.

**Components — dependencies point inwards.**

```
        main.py            (reads env once, wires everything, thin)
           │
   ┌───────┼─────────────────────┬──────────────────┐
   ▼       ▼                     ▼                  ▼
channel_  channel_          orchestrator.py     pair_cli.py
cli.py    telegram.py            │                  │
   └───────┴────────►  agent_types.py ◄─────────────┘
                            ▲  ▲  ▲
                            │  │  └── budget.py, telemetry.py   (pure + clock)
                            │  └───── pairing.py                (pure + file)
                            └──────── llm.py, fs_client.py      (adapters)
                                            │
                                       fs_mcp.py                (separate process)
```

`agent_types.py` depends on nothing. The pure core (`budget`, `pairing`, the sandbox rule in
`fs_mcp`) performs no network I/O and reads no clock it was not given. Effects live in
`llm.py`, `fs_client.py`, the two channel adapters and `main.py`.

## 6. Implementation Map

| Chapter primitive (§) | Implementation |
| --------------------- | -------------- |
| State-machine orchestrator (§13.10.5) | `src/orchestrator.py` `run(msg, deps)` |
| Pairing gate (§13.10.1 (a)) | `src/pairing.py` + the `pairing.check` transition |
| MCP filesystem sandbox (§13.10.1 (b)) | `src/fs_mcp.py` `resolve_in_sandbox` + `src/fs_client.py` |
| Vision-capable model (§13.10.1 (c)) | `ImageBlock` → Anthropic base64 `image` content block |
| OTel-shaped spans (§13.10.1 (d)) | `src/telemetry.py`, JSON lines on stderr |
| Budget (§13.10.1 (e)) | `src/budget.py` `Budget` + `BudgetReason` |
| Channel abstraction (§13.10.2) | `src/channel_{cli,telegram}.py` + `ChannelMessage` |
| Operator pairing CLI | `src/pair_cli.py` (the manuscript's `openclaw pairing approve …`) |
| Sandbox-root fixture | `agent-home/` (the default `AGENT_HOME`) |

## 7. Summary

This is the **operating-system-level personal agent**: the smallest project that exhibits
filesystem sandboxing, sender approval, budgets and tracing under one orchestrator. It
deliberately implements its own state machine over the `anthropic` SDK rather than depending on
a higher-level agent framework, and it ships its own MCP filesystem server rather than
depending on a published one — because the containment rule is the lesson, and a lesson you
import from npm is a lesson you cannot read. Ch14 replaces `telemetry.py` with a real OTel SDK;
Ch15 wraps the model call in a compliance proxy; Ch16 scales this same chassis across cloud and
edge.

## 8. References

- Manuscript: Ch13 §13.10 in full (orchestrator, state machine, listing).
- TypeScript original: `agentic-ai-architectures/examples/ch13-advanced-agentic/personal-agent/`
  (`src/{orchestrator,budget,pairing,fs-mcp,llm,telemetry,types,channel-cli,channel-telegram,main,pair-cli}.ts`,
  `src/orchestrator.test.ts`, `agent-home/`).
- Python code: `src/*.py`, `tests/*.py`, `tests/live/test_smoke.py`, `agent-home/`.
- External: `anthropic`, `mcp` (official Python SDK), `python-telegram-bot` (optional extra).
- Cross-chapter: Ch4 (Anthropic tool-use loop), Ch12 (MCP stdio recipe), Ch14 (real OTel),
  Ch15 (governance proxy), Ch16 (cloud + edge scaling).
