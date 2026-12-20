# Archetype Arena

Chapter 10 — [`Team Archetypes`](../../ch10-team-archetypes/) · Python replica of the TypeScript
original at
[`agentic-ai-architectures/examples/ch10-team-archetypes/archetype-arena`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch10-team-archetypes/archetype-arena).

Stack: **openai** (pointed at OpenRouter) + **pydantic**. Zero new dependencies — both are
already root deps of this repo.

## Product design

See [`docs/PRODUCT.md`](./docs/PRODUCT.md) for the unified PRD / SPEC / user stories / architecture for **Archetype Arena**.

![Screenshot](./docs/screenshot.png)

## Architecture

Same topology as the TypeScript original — developer → CLI → the four archetype runners → the
shared agent primitive → the LLM seam → `MockLlm` (offline) or `OpenRouterLlm` (live).

**Context.**

![Context](./docs/context.png)

**Components** — the shared ticket fixture and agent primitive feeding all four archetype
modules, each reporting into `MetricsCollector`, all rolled up by `compare`.

![Components](./docs/components.png)

**Runtime** — one `compare` run: for each archetype, a fresh `MetricsCollector`, then the
archetype's own resolution shape (hierarchical's classify→delegate→QA, consensus's
propose→vote, round-robin's rotation, blackboard's bid rounds→claim), ending in the metrics
table.

![Runtime](./docs/runtime.png)

## What it demonstrates

Four canonical multi-agent team topologies (§10.1), all run over the same shared workload of four
support tickets (`src/tickets.py`) so they can be compared head to head, plus a `compare` mode that
prints the §10.5-style metrics table.

| Archetype | File | §10.1 strength | §10.1 weakness, made visible in the metrics |
| --- | --- | --- | --- |
| Hierarchical / Boss-Worker | `src/archetypes/hierarchical.py` | Debuggable — one supervisor owns every routing and QA decision, easy to audit | Supervisor is a serial bottleneck: it participates (classify + QA) in *every* ticket |
| Consensus / Voting | `src/archetypes/consensus.py` | Better accuracy on contested calls — a majority vote resists a single agent's bad judgment (see ticket T4) | ~3x token cost: three generalists propose per ticket instead of one |
| Round-Robin / Dispatcher | `src/archetypes/round_robin.py` | Cheapest coordination — zero LLM calls in dispatch, workers run concurrently | No specialisation: a generalist writes the weaker answer on the hard/contested tickets |
| Peer-to-Peer / Blackboard | `src/archetypes/blackboard.py` | Emergent fit — specialists self-select via confidence bidding, no central authority | Hard to terminate: needs a `max_rounds` hard stop, and can end a run with tickets unclaimed |

The shared workload (`T1`..`T4`) is deliberately built so no single archetype dominates: a trivial
account ticket, a hard technical one, a clear-cut billing one, and a contested
retention-vs-bug-fix ticket that consensus and hierarchical resolve differently than round-robin.

Every archetype is built from one primitive: `make_agent(role, system_prompt, llm).ask(user,
schema)` (`src/agent.py`) — a single LLM call, JSON-parsed and pydantic-validated at the boundary,
with one typed-error-fed-back retry. `MetricsCollector` (`src/metrics.py`) records wall-clock time
(injected `Clock`, never a real wall clock in tests), total LLM calls, *coordination calls* (calls
that don't themselves produce a final `draft_reply` — classification, bids, votes, QA), tokens, and
tickets resolved.

## Module layout

```
src/
├── llm.py                    # the LLM seam — Llm, MockLlm, OpenRouterLlm, make_llm
├── agent.py                  # make_agent() — one LLM call + pydantic validation + retry-once
├── tickets.py                # the shared four-ticket workload + TicketResolution model
├── metrics.py                # MetricsCollector — wall ms, LLM calls, coord calls, tokens
├── trace.py                  # aligned trace printer + injectable Clock
├── archetypes/
│   ├── hierarchical.py       # supervisor classify → delegate → QA (§10.1 boss-worker)
│   ├── consensus.py          # 3 generalists propose (asyncio.gather) → vote → moderator
│   ├── round_robin.py        # deterministic LLM-free dispatch across a flat pool
│   └── blackboard.py         # confidence-bid speaker selection, max_rounds hard stop
├── compare.py                 # runs all four, renders the §10.5-style metrics table
└── main.py                    # CLI entry point
tests/
├── conftest.py
├── test_metrics.py
├── test_agent.py
├── test_archetypes.py
├── test_compare.py
└── live/test_smoke.py        # @pytest.mark.live — hierarchical over T1, live
```

## Prerequisites

- **uv** — this repo's package/venv manager (root `pyproject.toml`)
- An **OpenRouter** API key for live runs — https://openrouter.ai/keys (offline runs need no key at all)

```bash
cp examples/ch10-team-archetypes/archetype-arena/.env.example examples/ch10-team-archetypes/archetype-arena/.env
$EDITOR examples/ch10-team-archetypes/archetype-arena/.env   # set OPENROUTER_API_KEY (only needed for live)
```

## Quick start

No API key needed — every archetype runs against a scripted, deterministic `MockLlm`.

```bash
uv run python examples/ch10-team-archetypes/archetype-arena/src/main.py                # compare (default)
uv run python examples/ch10-team-archetypes/archetype-arena/src/main.py hierarchical
uv run python examples/ch10-team-archetypes/archetype-arena/src/main.py consensus
uv run python examples/ch10-team-archetypes/archetype-arena/src/main.py roundrobin
uv run python examples/ch10-team-archetypes/archetype-arena/src/main.py blackboard
```

### Run live

```bash
cp examples/ch10-team-archetypes/archetype-arena/.env.example examples/ch10-team-archetypes/archetype-arena/.env
# edit .env with a real OPENROUTER_API_KEY
uv run python examples/ch10-team-archetypes/archetype-arena/src/main.py
```

With `OPENROUTER_API_KEY` set, `make_llm()` swaps in `OpenRouterLlm` (the `openai` SDK against
`https://openrouter.ai/api/v1`) — the same code path, same scripts unused, real model calls instead.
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
uv run python examples/ch10-team-archetypes/archetype-arena/src/main.py
```

The four-archetype comparison took about 11 minutes on a laptop without a GPU.

A 4 B model is slower and less reliable than a hosted one. In the recorded run, every reply parsed, but the supervisor rejected two of four drafts and one specialist claimed all four tickets in the blackboard archetype. The full record is in [`results/local-model-2026-12-19.md`](../../../results/local-model-2026-12-19.md), and the offline test `tests/test_base_url.py` checks that the variable is read and that the default is unchanged. Live runs are not part of the test suite.

## Tests

```bash
uv run pytest examples/ch10-team-archetypes/archetype-arena/tests                 # offline + keyless by default
uv run pytest examples/ch10-team-archetypes/archetype-arena/tests -m live         # live suite, requires a real key in .env
```

29 offline tests (metrics math with a fake clock; `MockLlm` ordering, usage estimate and drain
error; `agent.ask`'s one retry on a schema-invalid reply; vote counting incl. a 3-way tie routed to
the moderator; round-robin's deterministic rotation T1..T4 → W1,W2,W3,W1; blackboard terminating
both on an empty board and via the `max_rounds` hard stop with unclaimed tickets reported;
hierarchical routing each ticket to the specialist the supervisor chose; a stringified priority
coerced at the boundary; `compare`'s 4-row table with all tickets resolved, consensus's ≥3x
per-ticket resolution-call cost versus hierarchical, and round-robin's zero coordination calls).
Plus one `@pytest.mark.live` smoke test (hierarchical over ticket T1 only), excluded by the root
pytest config's default `-m "not live"`.

## The metrics table

Sample `compare` output (offline, `MockLlm`, wall-ms will vary run to run — everything else is
deterministic):

```
| Archetype    | wall ms | LLM calls | coord calls | tokens | tickets resolved |
| ------------ | ------- | --------- | ----------- | ------ | ----------------- |
| hierarchical |     0.7 |        12 |           8 |    969 |                 4 |
| consensus    |     1.4 |        12 |           0 |   1347 |                 4 |
| round-robin  |     0.5 |         4 |           0 |    378 |                 4 |
| blackboard   |     0.6 |        20 |          16 |   2299 |                 4 |
```

`compare` also prints a closing note mapping the rows back to §10.4 (hierarchical → debuggable,
consensus → contested-ticket accuracy, round-robin → throughput, blackboard → emergent fit) and how
to extend this into the full §10.5 empirical comparison protocol: repeat each run N trials and
average, add a workload with a strict ordering dependency between tickets, and add an
LLM-as-judge quality pass alongside these mechanical metrics.

## What this hands-on demonstrates

- **One agent primitive, four topologies** — every archetype is built from the same
  `make_agent(role, system_prompt, llm).ask()`; the *only* thing that differs between hierarchical,
  consensus, round-robin, and blackboard is the control flow wired around that primitive. See
  `src/agent.py` + `src/archetypes/*.py`.
- **The LLM seam as an offline/live switch** — `make_llm()` picks `MockLlm` or `OpenRouterLlm` from
  one env var; every archetype's `run()` call shape is identical either way. See `src/llm.py`.
- **Coordination cost made measurable** — `MetricsCollector.record()` tags every call as
  coordination or resolution, so the trade-offs §10.1 names in prose (bottleneck, 3x cost, zero
  coordination, bidding chatter) fall out of a table instead of being asserted. See
  `src/metrics.py`.
- **Deterministic concurrency** — `MockLlm.complete()` does no real I/O, so `asyncio.gather` fan-out
  (consensus's 3 proposers, round-robin's 3 workers) still consumes the scripted responses in a
  fixed, reproducible order. See `src/llm.py`.
- **JSON + pydantic at the boundary, with a typed retry** — a failed parse feeds the schema error
  back to the model once before giving up, matching the TS zod behavior. See `src/agent.py`.

## Simplifications vs the TypeScript version

- **Structured output**: native JSON mode + a validated `pydantic` model at the boundary, instead
  of zod — same "typed error fed back to the model" retry behavior.
- **Concurrency**: round-robin's workers and consensus's three proposers fan out via
  `asyncio.gather` (the async analogue of the TS `Promise.all`); `MockLlm.complete` does no real
  I/O, so under `asyncio.gather` the scripted responses are still consumed in a fixed, deterministic
  order — offline runs are exactly reproducible.
- **No framework**: no Agents SDK / LangGraph / NeuronAI, matching the TS original — the chapter's
  whole point is that these four patterns are plain control flow over one visible LLM call; a
  framework would hide exactly what's being taught.
- The offline mock demonstrates *pattern mechanics* (routing, voting, rotation, bidding), not model
  quality — the same honesty note the TS original and this repo's ch08 port both carry.

## What is deliberately absent

- **Multi-trial statistics** — `compare.py` runs each archetype once; N-trial averaging (§10.5) is
  the first named extension, not built here.
- **A strictly-sequential workload** — all four tickets are independently resolvable in any order;
  a workload with a real ordering dependency is out of scope.
- **An LLM-as-judge quality pass** — "tickets resolved" is a count, not a quality score; scoring
  `draft_reply` against a rubric is named as a §10.5 extension, not implemented.
- **Native tool-calling / function-calling APIs** — structured output is JSON mode + pydantic on
  purpose, matching the TS original's JSON-in-text approach.
- **A real ticketing-system integration** — `tickets.py` is a fixed, four-row fixture, not a live
  queue/webhook consumer.

## Environment variables

- `OPENROUTER_API_KEY` — Required for live runs and the live test. Unset → every archetype runs
  offline against the deterministic `MockLlm`.
- `OPENROUTER_MODEL` — Primary model (default `~google/gemini-flash-latest`).
- `OPENROUTER_MODEL_SMALL` — Small/cheap tier (default `~anthropic/claude-haiku-latest`).
- `OPENROUTER_MODEL_FRONTIER` — Frontier tier (default `~google/gemini-pro-latest`); not used by any
  archetype directly today, kept for parity with the shared LLM seam and available to a future
  routing extension.

The defaults are OpenRouter's rolling aliases, which always point to the newest model of a family; the book prints `google/gemini-2.5-flash` and `google/gemini-2.5-pro`, which OpenRouter stopped serving in December 2026. Set the variable to pin a specific model.

## Cross-chapter ties

| Chapter | Connection |
| ------- | ---------- |
| Ch 3 §3.2.3 "digital common sense" | `agent.py`'s typed-error-fed-back retry-once is this pattern applied to schema validation. |
| Ch 4 Loop Pattern | Each archetype's per-ticket loop is a Plan-Act-Observe loop wired differently per topology. |
| Ch 10 §10.2.1 Contractor Paradigm | Hierarchical's supervisor/specialist split is the Contractor Paradigm made runnable. |
| Ch 11 / Ch 12 A2A / MCP | Out of scope here; these archetypes are the coordination patterns those protocols would carry between agents. |
| TypeScript original | This project is a line-for-line faithful port; see [Simplifications vs the TypeScript version](#simplifications-vs-the-typescript-version) for the exact deviations. |

## License

MIT — see the repository root `LICENSE`.
