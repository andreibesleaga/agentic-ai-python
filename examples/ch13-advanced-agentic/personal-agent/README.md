# Personal Agent

Chapter 13 — [`OS-Level Personal Agents`](../) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch13-advanced-agentic/personal-agent`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch13-advanced-agentic/personal-agent).

Stack: **anthropic** + **mcp** (both already in the repo root `pyproject.toml`), plus the
optional **python-telegram-bot** extra. No new dependency.

## What it demonstrates

The simplest local personal agent that exhibits every Chapter 13 primitive at once:

| Primitive | Where it lives |
| --------- | -------------- |
| **State-machine orchestrator** | `src/orchestrator.py` — `run(msg, deps)`, the §13.10.4 diagram as one coroutine |
| **Filesystem sandbox** | `src/fs_mcp.py` — this example's *own* MCP server, confined to `AGENT_HOME` |
| **MCP stdio client** | `src/fs_client.py` — spawns that server on `sys.executable`, same recipe as ch12 |
| **Multi-channel** | `src/channel_cli.py` + `src/channel_telegram.py` → one `ChannelMessage` |
| **Multi-modal** | base64 `image` content blocks forwarded to a vision-capable model |
| **DM-pairing gate** | `src/pairing.py` + `src/pair_cli.py` — no tokens spent on unapproved senders |
| **Per-run budget** | `src/budget.py` — token / iteration / wall-clock caps, injectable clock |
| **OTel-shaped spans** | `src/telemetry.py` — one JSON line per span on stderr (Ch14 swaps in real OTel) |
| **The LLM seam** | `src/llm.py` — real / offline clients behind one protocol |

See [`docs/PRODUCT.md`](./docs/PRODUCT.md) for the full PRD / SPEC / user stories / architecture.

### The sandbox, which is the point

`src/fs_mcp.py` is a real MCP server, launched as a real subprocess, bound to one directory.
Every path it is asked for goes through `resolve_in_sandbox(root, path)` before a file is
touched:

1. relative paths are anchored to the workspace root (`notes.md` means `<root>/notes.md`,
   never "whatever the server's CWD happens to be");
2. absolute paths are *not* rewritten into the sandbox — they are checked and rejected;
3. the candidate is fully resolved, which collapses `..` **and follows symlinks**, and the
   result must still sit under the resolved root.

Rule 3 is the one that matters: a symlink inside the workspace pointing at `/etc` is the
classic bypass, and a string-prefix check would wave it through. `tests/test_sandbox.py`
pins all three rules including the rejection cases; `tests/test_fs_mcp.py` proves they
survive the protocol boundary and that a refusal comes back as `isError` text rather than
as bytes.

## Module layout

```
src/
├── agent_types.py       # ChannelMessage, Span, Usage, AgentOk | AgentFailure — no deps
├── budget.py            # token / iteration / wall-clock caps, injectable clock
├── telemetry.py         # OTel-shaped JSON span emitter (stderr)
├── pairing.py           # DM-pairing allowlist over a JSON file
├── fs_mcp.py            # the sandboxed filesystem MCP server + resolve_in_sandbox()
├── fs_client.py         # MCP stdio client that spawns it; FileReader protocol
├── llm.py               # the Anthropic seam: AnthropicLlm, OfflineLlm, make_llm()
├── orchestrator.py      # run(msg, deps): pairing -> llm -> tool -> llm, under budget
├── channel_cli.py       # stdin/stdout adapter
├── channel_telegram.py  # python-telegram-bot adapter (optional extra, lazy import)
├── pair_cli.py          # operator CLI: list / approve / approve-code / revoke
└── main.py              # entry point: read config once, wire, start channels
tests/
├── conftest.py          # puts src/ on sys.path for import-without-install
├── test_orchestrator.py # port of src/orchestrator.test.ts — acceptance (a)-(e)
├── test_sandbox.py      # the containment rule, incl. traversal + symlink escapes
├── test_fs_mcp.py       # real server subprocess over real stdio
├── test_budget.py       # pure logic, fake clock
├── test_pairing.py      # pure logic + the operator CLI
├── test_llm.py          # the offline script, the wire format, the fallback invariant
├── test_channels.py     # CLI adapter over StringIO; Telegram without the extra
└── live/test_smoke.py   # @pytest.mark.live — real model + real MCP server
agent-home/              # the shipped sandbox-root fixture (default AGENT_HOME)
```

## Run offline

No environment variables needed — this is the default.

```bash
echo "what's in notes.md?" | uv run python examples/ch13-advanced-agentic/personal-agent/src/main.py
```

Or interactively (Ctrl-D to exit):

```bash
uv run python examples/ch13-advanced-agentic/personal-agent/src/main.py
> what's in notes.md?
[offline mode] You asked: "what's in notes.md?". The file contains:
# Project Notes
…
```

Spans go to stderr, replies to stdout — the same split the MCP transport requires:

```
{"span": "pairing.check", "attrs": {"channel": "cli", "fromId": "local-cli"}, "ms": 0.18}
{"span": "llm.call", "attrs": {"model": "claude-haiku-4-5", "iteration": 1}, "ms": 0.03}
{"span": "tool.read_text_file", "attrs": {"path": "notes.md"}, "ms": 12.0}
{"span": "llm.call", "attrs": {"model": "claude-haiku-4-5", "iteration": 2}, "ms": 0.06}
{"span": "result", "attrs": {"ok": true, "length": 745}, "ms": 0.04}
```

The file really was read through the MCP server subprocess — only the model is scripted.

## Run live (env vars)

```bash
cp examples/ch13-advanced-agentic/personal-agent/.env.example \
   examples/ch13-advanced-agentic/personal-agent/.env
$EDITOR examples/ch13-advanced-agentic/personal-agent/.env
export ANTHROPIC_API_KEY=sk-ant-...
uv run python examples/ch13-advanced-agentic/personal-agent/src/main.py
```

| Variable | Effect |
| -------- | ------ |
| `ANTHROPIC_API_KEY` | Unset → the deterministic scripted trace. Set → real vision + tool-use calls. |
| `ANTHROPIC_MODEL` | Model id. Default `claude-haiku-4-5` (the TypeScript original's). |
| `AGENT_HOME` | The sandbox root. Default: this example's `agent-home/`. |
| `TELEGRAM_BOT_TOKEN` | Unset → CLI only. Set → the Telegram adapter starts long polling. |
| `PAIRING_FILE` | Where the allowlist lives. Default: this example's `pairing.json`. |
| `BUDGET_MAX_TOKENS` / `BUDGET_MAX_ITERATIONS` / `BUDGET_MAX_WALLCLOCK_MS` | Caps; defaults 50000 / 6 / 30000. |

### Telegram, end to end

```bash
uv sync --extra telegram        # the optional dependency, not installed by default
```

1. Talk to [@BotFather](https://t.me/BotFather), `/newbot`, copy the token.
2. `TELEGRAM_BOT_TOKEN=…:… uv run python .../src/main.py`.
3. DM your bot. It replies with a pairing-required message quoting your user id.
4. Approve it on the host:

```bash
uv run python examples/ch13-advanced-agentic/personal-agent/src/pair_cli.py approve telegram <your-id>
# or redeem the issued code:
uv run python examples/ch13-advanced-agentic/personal-agent/src/pair_cli.py approve-code AB12CD
uv run python examples/ch13-advanced-agentic/personal-agent/src/pair_cli.py list
```

5. DM the bot again — it now answers from `AGENT_HOME`. Send a screenshot and it describes
   it (needs a real `ANTHROPIC_API_KEY`; offline mode ignores the image).

## Test

```bash
# offline, keyless, no network, no Docker (this is what CI runs)
uv run pytest examples/ch13-advanced-agentic/personal-agent/tests -q

# live smoke: real model + real MCP server subprocess
ANTHROPIC_API_KEY=sk-ant-... uv run pytest -m live \
    examples/ch13-advanced-agentic/personal-agent/tests/live -q
```

`tests/test_orchestrator.py` is the case-for-case port of the TypeScript `orchestrator.test.ts`
and pins every §13.10.1 acceptance criterion:

- **(a)** an un-paired sender returns `pairing_required` with **zero** LLM and FS calls;
- **(b₁)** an approved sender's `read_text_file` tool dispatch produces an answer quoting the file;
- **(b₂)** a `..` path is refused, surfaced as `tool_result.is_error`, and the next turn refuses —
  never raw bytes, never a crash;
- **(c)** a message with `image_base64` puts an Anthropic `image` block on the wire with the
  right `media_type`;
- **(d)** the trace records `pairing.check → llm.call → tool.read_text_file → llm.call → result`;
- **(e)** an always-`tool_use` model is halted at `max_iterations` with `budget_exceeded`.

## Architecture (the §13.10.4 state diagram)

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

Every arrow is one `telemetry.span(name, attrs, fn)` call in `src/orchestrator.py`.

## Simplifications vs the TypeScript version

- **The MCP filesystem server is ours, not npm's.** The TypeScript `fs-mcp.ts` is only a
  *client*: it spawns `@modelcontextprotocol/server-filesystem` with `bunx`, so the sandbox
  rule the chapter is teaching lives in someone else's package. The Python port ships the
  server itself (`src/fs_mcp.py`, ~100 lines) and keeps the client (`src/fs_client.py`)
  as the port of `fs-mcp.ts`. This makes the
  containment rule directly unit-testable — which is the whole reason the example exists.
  Tool names (`read_text_file`, `list_directory`) and the anchoring behaviour are unchanged.
- **`types.ts` → `agent_types.py`.** A module named `types.py` on `sys.path` would shadow the
  standard library's `types`. Same contents, same field names.
- **`AgentResult` is two dataclasses, not a union with a literal tag.** `AgentOk` and
  `AgentFailure`, discriminated by `.ok`, because Python has no discriminated-union narrowing.
  Field names and the `reason` set are identical.
- **The Anthropic client degrades instead of raising.** The TypeScript client lets a provider
  error propagate into `reason: "llm_error"`. This repo's house invariant is stricter — key
  present but the call raises must produce the *same* deterministic output as no key at all —
  so `AnthropicLlm` falls back to `OfflineLlm`. The orchestrator's `llm_error` path is kept
  and tested (any injected client that raises still produces it).
- **Everything is `async`, and the pairing store is not.** The MCP client and the Anthropic
  SDK are genuinely async, so the orchestrator and the channels are too. Pairing is plain
  synchronous file I/O; `Telemetry.span` accepts both, exactly as the TypeScript
  `() => Promise<T> | T` signature did.
- **The CLI adapter lost its promise chain.** Node's `readline` fired queued `line` events
  concurrently and needed one; `await` in a loop is ordered by construction.
- **`PairingManager.revoke()` is a method.** In TypeScript, `pair-cli.ts` rewrote
  `pairing.json` by hand for `revoke`; here the store owns its own file and the CLI does no
  I/O.
- **Clocks are injected.** `Budget` and `Telemetry` take a clock parameter (`monotonic_ms` in
  production, a fake in tests) instead of calling `Date.now()`. No test asserts on wall time
  and none sleeps.
- **No diagram PNGs.** The TypeScript example ships them; `docs/PRODUCT.md`
  here describes the same three views in text.
- **Out of scope, as in the original.** OmniParser screen parsing (§13.5.2), Computer Use,
  NVIDIA OpenShell sandboxes, evolutionary swarms, AP2 wallet — the §13.10.1 PRD excludes
  them explicitly.

## Where this slots into the book

| Chapter | Connection |
| ------- | ---------- |
| Ch 4 §4.8 `research-loop` | The Anthropic tool-use loop pattern this orchestrator extends. |
| Ch 12 §12.9 `enterprise-telemetry` | The MCP stdio server/client recipe reused verbatim here. |
| Ch 14 | `telemetry.py` becomes a real OpenTelemetry SDK; call sites do not change. |
| Ch 15 `compliance-proxy` | The policy boundary (allowlist + content safety) moves out of process. |
| Ch 16 §16.7 | This same orchestrator, wrapped in a Kubernetes Agent Sandbox. |

A real deployment must tell users they are talking to an AI system (EU AI Act, Article 50(1)).

## License

MIT — see [LICENSE](../../../LICENSE).
