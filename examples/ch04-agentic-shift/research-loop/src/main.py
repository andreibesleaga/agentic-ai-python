"""ch04 research-loop entry point.

Ask the default question:
    uv run python examples/ch04-agentic-shift/research-loop/src/main.py

Ask your own (the question is argv[1]):
    uv run python examples/ch04-agentic-shift/research-loop/src/main.py "Why ReAct?"

Resume a previous session (a stable thread id replays its checkpoint):
    THREAD_ID=<previous-id> \
        uv run python examples/ch04-agentic-shift/research-loop/src/main.py "..."

With no `ANTHROPIC_API_KEY` set the loop runs against the deterministic
offline client in `src/llm.py`, exercises the full Thought -> Act -> Observe
path, and always exits 0.
"""

from __future__ import annotations

import asyncio
import os
import sys
import uuid

from checkpoint import CheckpointStore
from llm import make_client
from loop import LoopConfig, run_loop

DEFAULT_QUESTION = "What is the current status of the EU AI Act's GPAI enforcement timeline?"

RULE = "─" * 61


def main(argv: list[str]) -> int:
    question = argv[1] if len(argv) > 1 else DEFAULT_QUESTION

    # A stable thread id lets you resume the same session across restarts.
    thread_id = os.environ.get("THREAD_ID") or str(uuid.uuid4())

    print(f"\nresearch-loop  thread={thread_id}\n")

    # The edge: every environment read and every collaborator is built here.
    answer = asyncio.run(
        run_loop(
            thread_id,
            question,
            client=make_client(),
            store=CheckpointStore.from_env(),
            config=LoopConfig.from_env(),
        )
    )

    print(f"\n── Final Answer {RULE[15:]}\n")
    print(answer)
    print(f"\n{RULE}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
