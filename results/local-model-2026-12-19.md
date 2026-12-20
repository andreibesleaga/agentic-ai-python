# Local model runs

As of 2026-12-19. One live run per example against Ollama (`http://localhost:11434/v1`, model `gemma3:4b`, 4 B parameters, Q4_K_M), on one laptop with no GPU settings changed. Nothing here is part of CI; the outcome of a small model varies from run to run, so treat each row as one observation.

Environment for every run (set in the shell, no `.env` file):

```
OPENROUTER_BASE_URL=http://localhost:11434/v1
OPENROUTER_API_KEY=ollama
OPENROUTER_MODEL=gemma3:4b
OPENROUTER_MODEL_SMALL=gemma3:4b      # patterns-sampler and archetype-arena only
OPENROUTER_MODEL_FRONTIER=gemma3:4b   # patterns-sampler and archetype-arena only
```

| Example | Command | Exit | Time | What happened |
| --- | --- | --- | --- | --- |
| patterns-sampler (all eight demos) | `uv run python examples/ch03-agentic-patterns/patterns-sampler/src/main.py` | 1 | 153 s | Demo 01 ran 10 turns and ended with the corridor still dirty. Demo 02 stopped the whole run: the server answered HTTP 500 (`prediction aborted, token repeat limit reached`), the SDK raised, and the sampler does not catch it. |
| patterns-sampler, demo 01 | `... main.py 01` | 0 | 36 s | Finished; the loop used all 10 turns and the corridor was still dirty. |
| patterns-sampler, demo 02 | `... main.py 02` | 0 | 21 s | Finished; accepted at pass 1 with score 95. The same demo failed with the 500 above in the full run. |
| patterns-sampler, demo 03 | `... main.py 03` | 0 | 6 s | Finished with no final answer within the step budget. |
| patterns-sampler, demo 04 | `... main.py 04` | 1 | 7 s | The plan failed the schema (`steps.5.kind` was not one of the allowed step names) and the demo raised `planner returned bad plan`. |
| patterns-sampler, demo 05 | `... main.py 05` | 0 | 6 s | Finished; the supervisor logged `contract failed` once and the run went on to produce one bullet. |
| patterns-sampler, demo 06 | `... main.py 06` | 0 | 2 s | Finished; accepted at round 1 with score 85. |
| patterns-sampler, demo 07 | `... main.py 07` | 0 | 12 s | Finished. All three tiers were set to the same model, so all tasks used one tier; the hard task took 7.9 s and 308 tokens. |
| patterns-sampler, demo 08 | `... main.py 08` | 0 | 45 s | Finished; two handoffs and one blocked handoff, as designed. |
| archetype-arena (compare, four archetypes) | `uv run python examples/ch10-team-archetypes/archetype-arena/src/main.py` | 0 | 654 s | Finished; all four tickets resolved by every archetype. No reply needed a retry or failed to parse. The supervisor's quality check rejected two of four drafts (T1, T3). In the blackboard run the same specialist (`account`) claimed all four tickets, including the billing and technical ones. Wall time per archetype: hierarchical 118 s, consensus 74 s, round-robin 43 s, blackboard 436 s. |
| hybrid-agent | `uv run python examples/ch16-future-scalable-evolving/hybrid-agent/src/main.py` | 0 | 36 s | Finished; the model planned one `query_orders` call and the MCP server returned three orders. 345 tokens used. The model left out the `echo done` step that the offline planner adds. |

The sampler row for the full run counts its first attempt; the per-demo rows were run afterwards, one demo per process, to see which demos fail on their own.

## How the hybrid-agent run was set up

The agent needs an MCP server for the tool step. Smallest live path from the example's README:

1. Start the server in a second shell, with its database in a temporary folder so nothing is written into the repository: `MCP_DB_DIR=/tmp/hybrid uv run python examples/ch16-future-scalable-evolving/hybrid-agent/src/mcp_server.py` (it seeds 50 orders and listens on `http://127.0.0.1:8080/mcp`).
2. Run the agent with the environment above plus `REFLECTIONS_PATH=/tmp/hybrid/reflections.jsonl`.
3. Stop the server.

A failed model call in this example falls back to the offline planner, so the exit code alone does not show that the model was used. Here the token count (345, against 29 for the offline plan) and the plan itself (one step, not two) show that it was.
