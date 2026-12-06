# Observable Agent — Product Design

> Companion document for **Chapter 14 §14.9** of *Agentic AI Architectures* — Python replica of the TypeScript original at [`agentic-ai-architectures/examples/ch14-observability-testing-economics/observable-agent`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch14-observability-testing-economics/observable-agent). The project's [`../README.md`](../README.md) carries the guardrail table, the run/test instructions, and the full list of deviations from the TypeScript version; this PRODUCT.md is the unified product view.

## 1. Summary

The simplest observable autonomous agent: a ReAct-shaped loop with OTel telemetry at every level, three **hard guardrails** (token / iteration / wall-clock), a **circuit breaker** that degrades to a smaller model at 75 % of the token budget, and a **Verifier Agent** — different SDK, different model family, on purpose — that gates the final output. Every exit path, success or failure, is the same typed `Result`; the loop never raises on a model or transport failure, which is what keeps the guard reasons a *complete* failure taxonomy instead of a partial one.

Runs on Python against OpenRouter: the loop through the `openai` SDK (`base_url="https://openrouter.ai/api/v1"`), the verifier through the `anthropic` SDK against OpenRouter's Anthropic-shaped surface (`https://openrouter.ai/api`). Offline by default — with no `OPENROUTER_API_KEY` set, `src/llm.py` hands both roles deterministic stubs and the whole thing runs with zero network calls. Telemetry exports to the console by default and to any OTLP/HTTP receiver (Langfuse / Phoenix / Jaeger / Datadog) via one env var.

## 2. PRD (§14.9.1)

| Field | Specification |
| --- | --- |
| **Goal** | Run an autonomous task in a ReAct-style loop with full OTel telemetry, hard token / iteration / wall-clock guardrails, a Verifier Agent that gates the final output, and a circuit breaker that degrades to a smaller model when 75 % of the budget is consumed. |
| **Users** | A single developer running the agent locally; the production target is a Python service with OTel exporting to any compliant backend (Langfuse, Helicone, Phoenix, Datadog). |
| **Inputs** | A user goal in natural language; a tool catalog (not exercised in this minimal example — the manuscript explicitly defers tool dispatch). |
| **Outputs** | A typed `Result` (`{ok: True, output, iterations, total_tokens}` or `{ok: False, reason, iterations, total_tokens}`) plus an OTel trace tree on stdout (or to your configured OTLP endpoint). |
| **Non-goals** | AP2 / x402 / AgentKit integration; multi-agent orchestration; durable suspension. Those build on this chassis but are out of scope for the simplest example. |
| **Acceptance** | (a) Every step emits an OTel span with GenAI semantic-convention attributes. (b) `MAX_TOKENS`, `MAX_ITERATIONS`, and `MAX_WALL_CLOCK_MS` are enforced as hard runtime guards. (c) On 75 % budget consumption the loop degrades to a smaller model. (d) The Verifier Agent gates the final answer; rejection returns `{ok: False, reason: "verifier-rejected: …"}`. (e) The instrumentation pins to OTel (SemConv v1.36.0+) with the `gen_ai_latest_experimental` opt-in and is regression-tested against the current spec. (f) *Python addition:* the whole suite passes with no API key, no network, and no clock dependence. |

> **Fidelity note.** The table reproduces the manuscript's PRD as carried by the TypeScript original; the *Users* and *Outputs* rows are reworded for this Python / OpenRouter port, and criterion (d)'s rejection reason carries the verifier's explanation. Criterion (f) has no manuscript counterpart — it is this repo's keyless-green invariant.
>
> **Criterion (e) is not implemented here, exactly as in the TypeScript original.** `src/agent.py` and `src/verifier.py` set GenAI-style span attributes by hand (`gen_ai.system`, `gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens` / `gen_ai.usage.output_tokens`), but the project takes no version-pinned dependency on `opentelemetry-semantic-conventions`, does not set `OTEL_SEMCONV_STABILITY_OPT_IN=gen_ai_latest_experimental`, and has no test regression-checking the emitted attribute names against the current SemConv release. That is deliberate scope for a teaching example: the skeleton shows the *shape* of GenAI telemetry; pinning the convention version and regression-testing against it is production hygiene left to the reader.

## 3. SPEC — Functional & Non-Functional

**Functional**

- `src/agent.py` — `run_agent(goal, client=None, verifier_client=None, now=None)`: the ReAct loop, one span per transition, guards checked at the top of every iteration, `FINAL:` as the stop condition, verifier gate on the candidate answer.
- `src/verifier.py` — `verify(goal, candidate, client=None)`: the different-family verifier. PASS / `REJECT: <reason>` / anything else / empty all map to a `VerifierVerdict`; it never raises.
- `src/llm.py` — the LLM seam: narrow `AgentClient` / `VerifierClient` protocols, `OfflineAgentClient` / `OfflineVerifierClient` (deterministic, no clock, no network), `OpenRouterAgentClient` / `OpenRouterVerifierClient` (real SDKs, each wrapped so a provider error degrades instead of crashing), and the `make_*_client()` selection points.
- `src/instrument.py` — `init_tracing()` (`TracerProvider` + `SimpleSpanProcessor` + `ConsoleSpanExporter`, or `OTLPSpanExporter` when `OTEL_EXPORTER_OTLP_ENDPOINT` is set) and `get_tracer()`, both degrading to a no-op tracer when `opentelemetry-sdk` is absent.
- `src/config.py` — externalised constants: budget caps, `DEGRADE_AT`, the two gateway base URLs, the model trio, `has_api_key()` / `get_api_key()`.
- `src/result.py` — the typed pydantic `Result`.
- `src/main.py` — CLI entry: init tracing, run the goal (or the default one), print the `Result` as JSON, exit `0` / `1` / `99`.

**Non-functional**

- Python 3.11+ (clean on 3.12 / 3.13 / 3.14); uv-managed; tests via `pytest`.
- **Keyless-green:** the offline suite passes with no API key, no network, no Docker.
- **Deterministic:** no wall-clock, no randomness in logic or assertions. `run_agent` takes an injectable `now` and defaults to a *monotonic* millisecond clock; the wall-clock guardrail test drives a synthetic one.
- **Optional-at-import OTel:** `opentelemetry-sdk` is a root dependency, but `src/instrument.py` still guards the import and falls back to a no-op tracer with the same span surface. Installing the package changes behaviour, not code.
- OTel privacy default: prompt/response capture off (`OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false`); this example puts only metadata — model id, token counts, goal *length* — on spans, never message bodies.
- pydantic for the `Result` contract (zod's role in the TypeScript original).

**Out-of-scope**

- Tool dispatch; SemConv version pinning + regression tests (criterion (e)); AP2 / x402 wallets; durable execution.

## 4. User Stories

1. *As an SRE, I want every model call traced so that I can debug latency without instrumenting each chapter individually.*
   - Given `init_tracing()` runs before the first client is constructed, when the loop and the verifier run, `agent.execute` / `agent.plan` / `verifier.check` spans carry GenAI attributes and land on the console or the configured OTLP endpoint.

2. *As a finance lead, I want runaway loops bounded so that I never get a surprise bill.*
   - Given hard caps on tokens, iterations, and wall-clock time, when any cap is hit, the loop returns `{ok: False, reason: "budget-exhausted" | "iteration-cap" | "wall-clock-exceeded"}` — it does not ask, and the model cannot argue.

3. *As a quality engineer, I want a Verifier Agent of a different family so that single-model failure modes don't pass review.*
   - Given the primary loop runs a Gemini Flash model through the `openai` SDK, when the verifier grades the candidate it runs `~openai/gpt-mini-latest` through the `anthropic` SDK — different at both the SDK and model-family layer (§14.6.2).

4. *As an operator, I want graceful model degradation at 75 % budget so that a near-full budget still produces* some *answer.*
   - Given budget usage crosses `DEGRADE_AT`, when the next iteration starts, `model` swaps PRIMARY → SMALL, a `circuit-breaker.degrade` span event records the swap, and the agent continues.

5. *As a test author, I want the whole thing exercisable with no key so that CI never depends on a live model.*
   - Given the narrow client protocols and `tests/fakes.py`, when `uv run pytest .../tests` runs (default `-m "not live"`), 18 assertions covering every guard, the breaker, all four verdict shapes, and all three arms of the offline-fallback invariant pass with zero network calls.

## 5. Architecture

Same topology as the TypeScript original — this is a faithful port, so the diagrams are shared.

**Context.**

![Context](context.png)

**Runtime — ReAct + spans + budget + verifier.**

![Runtime](runtime.png)

**Components.**

![Components](components.png)

## 6. Implementation Map

| Chapter primitive (§) | Implementation |
| --- | --- |
| OTel + GenAI semantic conventions (§14.3) | `src/instrument.py` (provider + console/OTLP exporter + no-op fallback); attributes set in `src/agent.py` / `src/verifier.py` |
| Hard guardrails (§14.4) | `src/agent.py` — token / iteration / wall-clock checks at the top of every loop iteration |
| Circuit breaker (§14.4.2) | `src/agent.py` — the `DEGRADE_AT` branch + `circuit-breaker.degrade` span event |
| Verifier Agent (§14.6) | `src/verifier.py` — different SDK, different model family, via OpenRouter |
| LLM gateway pattern (§10.3.2) | `src/llm.py` + the two base URLs in `src/config.py` |
| The offline/live switch (repo invariant) | `src/llm.py` — `make_agent_client()` / `make_verifier_client()` |
| Acceptance harness (§14.9) | `tests/test_{budget,circuit_breaker,verifier,agent,llm}.py`, `tests/fakes.py`, `tests/live/test_smoke.py` |

## 7. Deviations from the TypeScript original

The full, honest list lives in the README's *Simplifications vs the TypeScript version* section. In brief: Traceloop is dropped in favour of plain `opentelemetry-sdk` (the spans were hand-written in both versions anyway); the OTel import is guarded so the example runs on this repo's root dependencies alone; the loop is synchronous rather than `async` (no concurrency to lose); `Result` is pydantic rather than zod; the guardrails and the breaker stay inline in the loop body rather than being extracted into `CircuitBreaker` / `BudgetTracker` classes, because the original has no such classes and the inline arithmetic *is* the lesson; the fakes drop an unused latency hook in favour of an injected synthetic clock; and — new here — `src/llm.py` adds the offline-fallback seam the TypeScript version does not have, since that version simply refuses to run without a key.

## 8. Summary

This project is the **Python runnable port** of §14.9.1–§14.9.4 — kept faithful on purpose. The extra lines over the manuscript skeleton are types, comments, dependency injection for testability, and boundary error handling. It is the smallest honest answer to "how do I instrument and gate an agent": three spans, three caps, one breaker, one verifier, one typed result, and a test suite that proves each of them fires without spending a cent. Ch15's `compliance-proxy` does this at the *network* layer (sidecar policy); Ch13's `personal-agent` (its `src/telemetry.py`) ships the stderr-shaped span path that this project upgrades to a real exporter.

## 9. References

- Manuscript: Ch14 §14.2.3 (privacy default), §14.3 (OTel), §14.4 (guardrails + breaker), §14.6 (Verifier), §14.9 (this hands-on).
- Code: `src/{agent,config,instrument,llm,main,result,verifier}.py`; `tests/`.
- External: `openai`, `anthropic` (both against the OpenRouter gateway), `pydantic`, `opentelemetry-sdk` (optional), `opentelemetry-exporter-otlp-proto-http` (optional, OTLP path only).
- Original: `agentic-ai-architectures/examples/ch14-observability-testing-economics/observable-agent` (TypeScript).
- Sibling port: PHP replica at `agentic-ai-php/examples/ch14-observability-testing-economics/observable-agent`.
