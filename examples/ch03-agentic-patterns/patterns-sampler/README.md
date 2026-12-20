# ch03 patterns-sampler (Python)

A Python port of the TypeScript `patterns-sampler`: eight tiny, self-contained demos, one
per agentic design pattern from Chapter 3. Each demo runs one fixed scenario end-to-end and
prints a readable, numbered trace. Every demo runs fully offline by default against a
deterministic scripted `MockLlm` — no API key, no network call, no randomness. Set
`OPENROUTER_API_KEY` to run the exact same code against real models. Zero new dependencies:
the whole sampler reuses the `openai` (against OpenRouter) and `pydantic` packages already
in the repo root `pyproject.toml`.

## Product design

See [`docs/PRODUCT.md`](./docs/PRODUCT.md) for the product view; diagrams in `docs/`.

![Screenshot](./docs/screenshot.png)

## Architecture

![Context](./docs/context.png)

![Components](./docs/components.png)

Same shape as the TypeScript original: one `Llm` seam (`src/llm.py`) with two
implementations, `OpenRouterLlm` (real) and `MockLlm` (a deterministic ordered script
queue). Structured output is validated with a small `pydantic` model per pattern instead of
zod, at the same JSON-in-text boundary (`parse_json`) — a parse failure returns a typed
error string fed back to the model on the next turn, never a raised exception. See
[`docs/runtime.png`](./docs/runtime.png) for a representative run (06 Evaluator-Optimizer)
through this seam.

## Module layout

```
src/
├── llm.py                       # the Llm seam: OpenRouterLlm, MockLlm, make_llm(), parse_json()
├── trace.py                     # numbered aligned trace printer
├── main.py                      # CLI entry: runs 01→08 in order, or one by number
└── patterns/
    ├── common.py                # shared PatternResult / RunOpts types
    ├── p01_five_step_loop.py
    ├── p02_reflection.py
    ├── p03_tool_use.py
    ├── p04_planning_dag.py
    ├── p05_supervisor_team.py
    ├── p06_evaluator_optimizer.py
    ├── p07_dynamic_routing.py
    └── p08_handoff_swarm.py
tests/
├── conftest.py                  # puts src/ on sys.path for import-without-install
├── test_llm.py                  # seam: MockLlm ordering + drain-raise, make_llm() selection, pydantic boundary
├── test_patterns.py             # one load-bearing invariant per pattern + the pure helpers
└── live/
    └── test_smoke.py            # @pytest.mark.live — one live call per pattern, excluded by default
```

## Prerequisites

- **Python** ≥ 3.11 and **uv** (repo root `pyproject.toml` supplies `openai` + `pydantic`).
- An **OpenRouter** API key — https://openrouter.ai/keys — only needed to run/test live; offline is the default and needs nothing.

```bash
cp examples/ch03-agentic-patterns/patterns-sampler/.env.example examples/ch03-agentic-patterns/patterns-sampler/.env
$EDITOR examples/ch03-agentic-patterns/patterns-sampler/.env    # set OPENROUTER_API_KEY (optional, live only)
```

## Quick start

No environment variables needed — this is the default.

```bash
# all 8 demos, in order
uv run python examples/ch03-agentic-patterns/patterns-sampler/src/main.py

# just one demo (e.g. Evaluator-Optimizer)
uv run python examples/ch03-agentic-patterns/patterns-sampler/src/main.py 06
```

Both exit `0` and print a numbered trace per demo.

To run live, export `OPENROUTER_API_KEY` (or set it in `.env`):

```bash
export OPENROUTER_API_KEY=sk-or-...
uv run python examples/ch03-agentic-patterns/patterns-sampler/src/main.py
```

The identical demo code now calls OpenRouter for real; `OPENROUTER_MODEL`,
`OPENROUTER_MODEL_SMALL`, and `OPENROUTER_MODEL_FRONTIER` override the default model tiers.
As in the TypeScript original, live mode is opt-in and a failing live call raises: unlike most
examples in this repo, this sampler does not fall back to its offline script once a key is set.

## Run with a local model (Ollama)

A free model on your own machine can stand in for OpenRouter. Install [Ollama](https://ollama.com). The address must use https, or plain http to this machine only; any other address is refused, because the API key goes with every request. Then:

```bash
ollama pull gemma3:4b
export OPENROUTER_BASE_URL=http://localhost:11434/v1
export OPENROUTER_API_KEY=ollama      # any non-empty value; Ollama ignores it
export OPENROUTER_MODEL=gemma3:4b
export OPENROUTER_MODEL_SMALL=gemma3:4b
export OPENROUTER_MODEL_FRONTIER=gemma3:4b
uv run python examples/ch03-agentic-patterns/patterns-sampler/src/main.py 06
```

A 4 B model is slower and less reliable than a hosted one. In one run the full set of eight demos stopped at the second one when the server returned an error; run a single demo (as above) to avoid that. Another demo got a plan with an unknown step name and raised, and two ended at their limits without finishing. The full record is in [`results/local-model-2026-12-19.md`](../../../results/local-model-2026-12-19.md), and the offline test `tests/test_base_url.py` checks that the variable is read and that the default is unchanged. Live runs are not part of the test suite.

## Tests

```bash
# offline, deterministic, no key needed (this is what CI runs)
uv run pytest examples/ch03-agentic-patterns/patterns-sampler/tests -q

# live smoke tests (one real call per pattern) - requires OPENROUTER_API_KEY
OPENROUTER_API_KEY=sk-or-... uv run pytest -m live \
    examples/ch03-agentic-patterns/patterns-sampler/tests/live -q
```

`tests/test_llm.py` covers the `llm.py` seam (MockLlm ordering + drain-raise, `make_llm`
selection, the pydantic structured-output boundary). `tests/test_patterns.py` covers one
load-bearing invariant per pattern, plus the pure helpers (`apply_action`, `call_tool`,
`ready_set`, `route_for`, the ping-pong guard). `tests/live/test_smoke.py` is marked
`@pytest.mark.live` and excluded by the repo's default `pytest` marker filter.

## What this hands-on demonstrates

| # | Pattern | File | Scenario |
|---|---------|------|----------|
| 01 | Five-Step Loop | `src/patterns/p01_five_step_loop.py` | Robot vacuum cleans a 5-cell corridor via scan-think-act-learn |
| 02 | Reflection | `src/patterns/p02_reflection.py` | Generator + critic refine a TypeScript ORM blurb against a 3-point rubric, with a best-of-N fallback |
| 03 | Tool Use & ACI | `src/patterns/p03_tool_use.py` | "Seconds in 3.5 weeks?" - a deliberately invalid tool call is rejected and retried |
| 04 | Planning / plan-as-DAG | `src/patterns/p04_planning_dag.py` | Lisbon trip brief: parallel ready-set scheduling (`asyncio.gather`) + one storm-triggered replan |
| 05 | Multi-Agent Collaboration (vertical) | `src/patterns/p05_supervisor_team.py` | Supervisor delegates researcher -> writer -> editor to produce a 3-bullet MCP explainer |
| 06 | Evaluator-Optimizer | `src/patterns/p06_evaluator_optimizer.py` | Tagline generator/evaluator on different model tiers, threshold 85, oscillation-stop, best-draft fallback |
| 07 | Dynamic Routing | `src/patterns/p07_dynamic_routing.py` | Three tasks classified by difficulty and routed to small/mid/frontier models, with a latency+token report table |
| 08 | Handoff / Swarm | `src/patterns/p08_handoff_swarm.py` | Sales -> tech -> billing handoff chain with shared state, announced handoffs, and a ping-pong guard |

**Use cases** (see each module's docstring for pattern-specific detail): incident-remediation
bots and warehouse pickers (01); code-gen/report QA (02); database/API tool orchestration, the
ACI boundary MCP later standardises (03); ETL pipelines and research fan-out (04); content and
code-review pipelines (05); ad copy, legal drafting, SQL optimization loops (06); cost-tiered
chatbots and support deflection (07); omni-domain support desks - the single-process analogue
of the cross-org A2A protocol in Chapter 11 (08).

## What is deliberately absent

Same no-framework stance as the TypeScript original — these belong in larger projects:

- **A framework or orchestration library** — no LangChain/LangGraph equivalent; plain functions over one `Llm` call each.
- **Native tool-calling APIs** — structured output is JSON-in-text validated with `pydantic` at the boundary instead.
- **Broad async adoption** — only `p04_planning_dag.run` is `async` (mirroring the TS `Promise.all`); every other pattern is a plain synchronous function.
- **OTel instrumentation / budget guardrails** — Chapter 14's `observable-agent` (TypeScript) is where the `Llm` seam idea grows spans and hard caps.

## Simplifications vs the TypeScript version

- **Structured output:** validated with a small `pydantic` model per pattern instead of zod -
  same "typed error fed back to the model" behaviour at the parse boundary. Tool argument
  schemas (`p03_tool_use.py`) use `pydantic`'s strict mode so a stringified number is rejected
  exactly like zod's default (non-coercing) `z.number()` would be.
- **Number formatting:** tool results are Python `str(float)`, so `convert_units` returns
  `"2116800.0"` where the TypeScript `String()` returns `"2116800"` (visible on demo 03's `tool.ok`
  trace line; the final answer is the same).
- **Concurrency:** only `p04_planning_dag.run` is `async` (it uses `asyncio.gather` for the
  DAG's ready-set, mirroring the TypeScript `Promise.all`); every other pattern is a plain
  synchronous function, matching the convention used throughout this port: async only where the
  TypeScript uses `Promise.all`, sync elsewhere.
- **08 Handoff / Swarm** was implemented from the behavioural spec in the TypeScript original
  (`agentic-ai-architectures/examples/ch03-agentic-patterns/patterns-sampler/`) (the TS `08-handoff-swarm.ts`
  landed concurrently). It diverges from the TS version in three documented ways: 4 scripted
  user turns instead of 3 (a dedicated 4th turn triggers and demonstrates the ping-pong guard),
  the guard reads the per-turn final-agent history rather than TS's per-hop visited list, and
  hops are capped at `MAX_HOPS_PER_TURN=3` (TS allows 4). Same invariants: announced handoffs,
  shared state travels, sales->tech->billing chain, one blocked ping-pong.
- Offline mock scripts demonstrate *pattern mechanics*, not model quality - the same honesty
  note the rest of this repo's ports carry.

## Cross-chapter ties

| Chapter | Connection |
| ------- | ---------- |
| Ch 4 §4.4 Loop Pattern | Five-Step Loop (01) is the canonical Plan-Act-Observe loop shown at its smallest. |
| Ch 7 §7.8 Validation Reasoning Loop | Tool Use & ACI's (03) typed-error retry is the same gating idea applied to a single tool call. |
| Ch 11 A2A | Handoff / Swarm (08) is the single-process analogue of the cross-org A2A protocol. |
| Ch 12 MCP | Tool Use & ACI (03) previews the tool-calling boundary MCP later standardises. |
| Ch 14 `observable-agent` (TypeScript) | Its Verifier Agent is the production form of Reflection (02) / Evaluator-Optimizer (06). |

## Prior art & further reading

- Vercel AI SDK ["Agents: Workflow patterns"](https://ai-sdk.dev/docs/agents/workflows) - the
  de-facto TypeScript catalog of Anthropic's five workflow patterns.
- `openai/openai-agents-js` [`examples/agent-patterns/`](https://github.com/openai/openai-agents-js/tree/main/examples/agent-patterns)
  and `examples/handoffs/` - handoffs as a named SDK primitive.
- `@langchain/langgraph-supervisor` / `-swarm` prebuilts.
- The theory dictionary for this chapter: [`../README.md`](../README.md).

## License

MIT — see [LICENSE](../../../LICENSE).
