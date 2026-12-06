# Observable Agent

Chapter 14 — [`Observability, Testing, Economics`](../../ch14-observability-testing-economics/) ·
Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch14-observability-testing-economics/observable-agent`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch14-observability-testing-economics/observable-agent).

Stack: **openai** (the ReAct loop, pointed at OpenRouter) + **anthropic** (the verifier, pointed at
OpenRouter's Anthropic-shaped surface) + **pydantic** — all three already root deps —
plus **opentelemetry-sdk** — also a root dep, so a normal install traces for real. The import is
still guarded, so the example keeps working if it is vendored out of this repo without its
dependency set.

## Product design

See [`docs/PRODUCT.md`](./docs/PRODUCT.md) for the unified PRD / SPEC / user stories / architecture
for **Observable Agent**.

![Screenshot](./docs/screenshot.png)

## What it demonstrates

The simplest observable autonomous agent (§14.9): a ReAct-shaped loop with **three hard
guardrails**, a **circuit breaker** that degrades to a cheaper model at 75 % of the token budget,
and a **Verifier Agent** — deliberately a different SDK *and* a different model family — gating the
final answer. Every level emits an OTel span with GenAI semantic-convention attributes.

The teaching point is the first fifteen lines of the loop body in `src/agent.py`: the guards run
*before* the model call, they are re-checked every iteration, and nothing the model emits can
override them.

| Guardrail / control | Constant | Value | Trips as |
| --- | --- | --- | --- |
| Token budget | `MAX_TOKENS` | `50_000` | `reason="budget-exhausted"` |
| Iteration cap | `MAX_ITERATIONS` | `8` | `reason="iteration-cap"` |
| Wall clock | `MAX_WALL_CLOCK_MS` | `30_000` | `reason="wall-clock-exceeded"` |
| Circuit breaker | `DEGRADE_AT` | `0.75` | `circuit-breaker.degrade` span event; model swaps PRIMARY → SMALL |
| Verifier gate | — | — | `reason="verifier-rejected: <why>"` |

Every one of those exits is a typed `Result`, never an exception — the failure taxonomy is data.

```
                    ┌───────────────────────┐
   user goal ──────▶│  agent.execute (root) │
                    └──────────┬────────────┘
                               │
                  ┌────────────▼────────────┐
                  │  for iter in range(8)   │
                  │                         │
                  │  ┌── budget meter ──┐   │  hard guards
                  │  │ tokens / time    │   │  → _terminate(span, reason)
                  │  └──────────────────┘   │
                  │                         │
                  │  ┌── circuit breaker ┐  │  total_tokens / MAX_TOKENS
                  │  │ degrade @ 75 %    │  │  ≥ 0.75 → swap to SMALL
                  │  └───────────────────┘  │
                  │                         │
                  │  agent.plan (span)      │  per-iter LLM call
                  │   ├─ openai SDK         │  primary / small model
                  │   └─ OpenRouter         │
                  │                         │
                  │  "FINAL:" in text       │
                  │       ├─ yes ──┐        │
                  │       └─ no    │        │
                  └────────────────┼────────┘
                                   │
                       ┌───────────▼──────────┐
                       │  verifier.check span │   different SDK
                       │  anthropic SDK       │   different model family
                       │  OpenAI gpt-mini     │   (Byzantine consensus §14.6.2)
                       └───────────┬──────────┘
                                   │
                       ┌───────────▼──────────┐
                       │ Result               │  typed, pydantic-validated
                       └──────────────────────┘
```

## Module layout

```
src/
├── config.py       # MAX_TOKENS / MAX_ITERATIONS / MAX_WALL_CLOCK_MS / DEGRADE_AT / model trio
├── result.py       # the pydantic Result model (zod ResultSchema → pydantic)
├── instrument.py   # OTel init — ConsoleSpanExporter by default, OTLP optional, no-op fallback
├── llm.py          # the LLM seam: client protocols, offline stubs, OpenRouter clients, factories
├── verifier.py     # verify(goal, candidate) — anthropic SDK + ~openai/gpt-mini-latest
├── agent.py        # run_agent(goal) — ReAct loop + budget meter + circuit breaker
└── main.py         # CLI entry point
tests/
├── conftest.py               # puts src/ on sys.path
├── fakes.py                  # in-test fakes for the OpenAI + Anthropic clients
├── test_budget.py            # MAX_TOKENS, MAX_ITERATIONS, MAX_WALL_CLOCK_MS hard guards
├── test_circuit_breaker.py   # degrade-at-75 % behaviour
├── test_verifier.py          # PASS / REJECT parsing
├── test_agent.py             # full loop: happy path + verifier reject + multi-iter
├── test_llm.py               # the offline-fallback invariant (Python-only addition)
└── live/test_smoke.py        # @pytest.mark.live — opt-in real OpenRouter smoke
```

## Prerequisites

- **uv** — this repo's package/venv manager (root `pyproject.toml`)
- An **OpenRouter** API key for live runs — https://openrouter.ai/keys (offline runs need no key)

```bash
cp examples/ch14-observability-testing-economics/observable-agent/.env.example \
   examples/ch14-observability-testing-economics/observable-agent/.env
$EDITOR examples/ch14-observability-testing-economics/observable-agent/.env   # OPENROUTER_API_KEY
```

## Run offline

No API key needed. `make_agent_client()` / `make_verifier_client()` hand back deterministic stubs,
the loop runs its full happy path (plan → `FINAL:` → verify → typed `Result`), and the process
exits 0.

```bash
uv run python examples/ch14-observability-testing-economics/observable-agent/src/main.py
uv run python examples/ch14-observability-testing-economics/observable-agent/src/main.py \
  "List three primes under 20. End with FINAL: <list>."
```

That prints the full trace tree ahead of the result, because `opentelemetry-sdk` is a root
dependency and a normal `uv sync` installs it. If the example is ever lifted out of this repo
*without* its dependencies, the guarded import degrades to no-op spans and the run prints a
one-line notice instead — the agent logic is identical either way.

Exit code mirrors the TypeScript original: `0` when the `Result` is ok, `1` when a guardrail tripped
or the verifier rejected, `99` on an unexpected error.

## Run live (env vars)

```bash
cp examples/ch14-observability-testing-economics/observable-agent/.env.example \
   examples/ch14-observability-testing-economics/observable-agent/.env
# edit .env with a real OPENROUTER_API_KEY
uv run python examples/ch14-observability-testing-economics/observable-agent/src/main.py
```

- `OPENROUTER_API_KEY` — required for live runs and the live test. Unset → deterministic offline
  stubs, zero network calls, zero cost.
- `OPENROUTER_MODEL_PRIMARY` — the loop's primary model (default `~google/gemini-flash-latest`).
- `OPENROUTER_MODEL_SMALL` — the circuit breaker's fallback (default `~anthropic/claude-haiku-latest`).
- `OPENROUTER_MODEL_VERIFIER` — deliberately a different family (default `~openai/gpt-mini-latest`).
- `OTEL_EXPORTER_OTLP_ENDPOINT` — optional OTLP/HTTP receiver; unset → `ConsoleSpanExporter`.
- `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT` — defaults to `false` per §14.2.3; this
  example never puts prompt or response bodies on a span regardless.

The defaults are OpenRouter's rolling aliases, which always point to the newest model of a family; the book prints `google/gemini-2.5-flash` and `google/gemini-2.5-pro`, which OpenRouter stopped serving in December 2026. Set the variable to pin a specific model.

### Wire it to a real backend

| Backend | Endpoint |
| --- | --- |
| **Local Jaeger** (`docker run jaegertracing/all-in-one`) | `http://localhost:4318/v1/traces` |
| **Phoenix** (open-source, Arize) | `http://localhost:6006/v1/traces` |
| **Langfuse** (self-hosted) | `https://<your-langfuse>/api/public/otel/v1/traces` |
| **Helicone** | `https://api.worker.helicone.ai/oai/v1/otel/v1/traces` (set headers) |
| **Datadog** (`dd-trace-agent`) | `http://localhost:4318/v1/traces` |

The OTLP path additionally needs `opentelemetry-exporter-otlp-proto-http`; if the endpoint is set
but that package is missing, `init_tracing()` falls back to the console exporter rather than
crashing the run.

## Test

```bash
uv run pytest examples/ch14-observability-testing-economics/observable-agent/tests -q   # keyless
uv run pytest examples/ch14-observability-testing-economics/observable-agent/tests -m live
```

18 offline tests — no key, no network, no clock: the three guardrails each proven to fire (the
wall-clock one against an injected synthetic `now`, never a `sleep`), the breaker's PRIMARY → SMALL
swap and its non-swap below threshold, all four verifier verdict shapes, the loop's happy /
reject / multi-iteration paths, and the three arms of the offline-fallback invariant. Plus one
`@pytest.mark.live` smoke test, excluded by the root pytest config's default `-m "not live"`.

## What this hands-on demonstrates

- **The L0 / L1 span hierarchy** — `agent.execute` (root) → `agent.plan` (per iteration) →
  `verifier.check`. See `src/agent.py`, `src/verifier.py`.
- **GenAI semantic-convention attributes** — `gen_ai.system`, `gen_ai.operation.name`,
  `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`.
- **Hard guardrails** — enforced inside the loop, non-overridable. `src/config.py` + `src/agent.py`.
- **Circuit breaker** — degrades PRIMARY → SMALL at `DEGRADE_AT = 0.75`, emitting a
  `circuit-breaker.degrade` span event.
- **Verifier Agent (§14.6)** — a different SDK calling a different model family on purpose, against
  the same OpenRouter gateway. See `src/verifier.py`.
- **Failure as data** — every exit is a `Result`; the loop never raises on a model or transport
  failure, so the guard reasons stay the complete failure taxonomy.
- **LLM gateway pattern (§10.3.2)** — every model call goes through OpenRouter; swap to LiteLLM or
  direct providers by editing two constants in `src/config.py`.

## Simplifications vs the TypeScript version

- **Traceloop is dropped.** The TypeScript version leans on
  `@traceloop/node-server-sdk` to auto-instrument the SDKs on construction; this port hand-writes
  the same three spans with the same attributes, so there is nothing left for an auto-instrumentor
  to add. Consequence: `src/instrument.py` is plain `opentelemetry-sdk` setup
  (`TracerProvider` + `SimpleSpanProcessor` + `ConsoleSpanExporter`), and the "no cloud dependency
  by default" property the TypeScript version buys with three Traceloop flags is free here.
- **The `opentelemetry-sdk` import is guarded, but the real SDK is what runs.** It *is* a root
  dependency (see `pyproject.toml`), so in any normal install these are genuine OTel spans. The
  `try/except ImportError` with a no-op fallback exists for the case where someone vendors this one
  example out of the repo without its dependency set — the example still runs rather than failing at
  import. Nothing about the agent logic changes between the two paths.
- **`SimpleSpanProcessor`, not `BatchSpanProcessor`** — the TypeScript version passes Traceloop
  `disableBatch: true` for the same reason: a teaching demo should flush its spans while you are
  still looking at the terminal.
- **An offline mode the TypeScript original does not have.** There, `getApiKey()` throws and the
  example refuses to run keyless. Here `src/llm.py` adds the repo-standard seam: no key →
  deterministic stubs; key present but the call raises → the *same* deterministic output, so a
  transport error never becomes an untyped fourth failure mode. `tests/test_llm.py` (6 cases) is
  the only test file with no TypeScript counterpart.
- **Synchronous, not `async`.** The TypeScript `runAgent` is async; there is no concurrency in the
  loop (each iteration depends on the previous one) and the `openai` Python SDK is synchronous by
  default, so the port is sync. The guard arithmetic — the part worth reading — is unchanged.
- **pydantic instead of zod** for `Result`; same five fields, same optionality, same non-negative
  integer constraints. `total_tokens` is the snake_cased `totalTokens`, and `VerifierVerdict.pass_`
  carries a trailing underscore because `pass` is a Python keyword.
- **No `CircuitBreaker` / `BudgetTracker` classes.** The TypeScript
  original has neither — both are a handful of lines inline at the top of the loop body, and
  extracting them into classes would add an abstraction the original does not have (and hide the
  one thing §14.9 wants you to see). The constants, thresholds, span event, and reason strings are
  identical; only the packaging is not.
- **`tests/fakes.py` drops `FakeChatResponse.delayMs`** — the TypeScript fake carried a latency hook
  that no test used, and this repo forbids `sleep()` in tests outright. The wall-clock guard is
  tested with an injected synthetic clock instead, which makes the assertion exact rather than
  probabilistic.
- **The live test's second gate is the pytest marker, not `RUN_LIVE_TESTS=1`.** The root config's
  `-m "not live"` already means a stray key in the shell cannot bill you from a plain
  `uv run pytest`, so the extra env-var gate would be belt-on-belt.
- **`now` defaults to a monotonic clock** (`time.monotonic() * 1000`), not `Date.now()`'s wall
  clock — so a clock change mid-run cannot fake, or mask, a guardrail trip.
- **Acceptance criterion (e) is still not implemented**, exactly as in the TypeScript original: the
  GenAI attribute names are written by hand, with no pinned `opentelemetry-semantic-conventions`
  dependency, no `gen_ai_latest_experimental` opt-in, and no regression test against the current
  SemConv release. That is deliberate scope for a teaching example.

## What is deliberately absent

- **Tool dispatch** — the loop's "no `FINAL:` yet" branch is where a real implementation would
  dispatch tools; the manuscript explicitly defers it.
- **AP2 / x402 / AgentKit (§14.8)** — no agentic-wallet integration.
- **Durable execution / Restate (§14.7)** — one library swap; out of scope here.
- **An L4 retrieval span (§14.2.1)** — one extra `start_as_current_span("retrieval")` on an
  embedding step.
- **Compliance-proxy enforcement (Chapter 15)** — the policy-as-code layer that short-circuits
  forbidden tool calls before the model sees them; that is ch15's `compliance-proxy`.

## Cross-chapter ties

| Chapter | Connection |
| --- | --- |
| Ch 3 §3.3.1 Reflection / §3.4.1 Evaluator-Optimizer | The Verifier Agent is the production form of the Evaluator-Optimizer pattern. |
| Ch 4 §4.4 Loop Pattern | `run_agent` is the canonical Plan-Act-Observe loop with a budget meter wrapped around it. |
| Ch 6 §6.6 Conscience Layer | The Verifier sits where a Conscience Layer would re-inject constraints — but it gates instead of re-injecting. |
| Ch 7 §7.8 Validation Reasoning Loop | Same gating idea, applied to the agent's *output* rather than to its *reasoning*. |
| Ch 10 §10.3 Hybrid SLM routing | The 75 % degrade-to-SMALL is the baby cousin of full hybrid SLM routing. |
| Ch 15 Compliance-proxy | The proxy sits *outside* this agent, enforcing policy-as-code on its outbound LLM calls. |
| Ch 17 §17.5 EcoTechnoPolitics | The token budget + circuit breaker are the material-accountability hooks for §17.5.2. |

## License

MIT — see the repository root `LICENSE`.
