"""ch08 multi-agent-etl entry point.

Run the pipeline:
    uv run python examples/ch08-kanban-pattern/multi-agent-etl/src/main.py

With no `OPENAI_API_KEY` set, all four agents run against the deterministic
fixture-parsing fake in `llm.py`; the board, the HITL pause and the reconciliation
are real, the "extraction" is not. Set a key and the identical pipeline calls
OpenAI instead.

Like the TypeScript original, this exits non-zero when the pipeline produces no
payload - a silent exit 0 on an empty result is how broken ETL reaches production.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from pathlib import Path

from kanban import WorkflowResult, WorkflowStatus
from llm import DEFAULT_EXTRACTION_MODEL, DEFAULT_REASONING_MODEL, FixtureLlm, make_llm
from pipeline import attach_auto_approval, build_team

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"


def read_api_key(env: Mapping[str, str]) -> str | None:
    """The TypeScript original accepts either name (`VITE_` prefixed for the
    playground build); keep both so the same `.env` works across the two repos."""
    return env.get("VITE_OPENAI_API_KEY") or env.get("OPENAI_API_KEY") or None


def exit_code_for(result: WorkflowResult) -> int:
    """Fail loudly: an empty payload means the pipeline did not actually produce
    data, and a board that never reached FINISHED did not finish. Either one is a
    non-zero exit so CI and shell callers can detect it."""
    if result.status is not WorkflowStatus.FINISHED:
        return 1
    return 0 if result.result.strip() else 1


def main(env: Mapping[str, str]) -> int:
    api_key = read_api_key(env)
    llm = make_llm(FixtureLlm(), api_key)
    team = build_team(
        llm=llm,
        samples_dir=SAMPLES_DIR,
        extraction_model=env.get("OPENAI_MODEL_EXTRACTION", DEFAULT_EXTRACTION_MODEL),
        reasoning_model=env.get("OPENAI_MODEL_REASONING", DEFAULT_REASONING_MODEL),
    )
    attach_auto_approval(team, print)

    mode = "live" if llm.live else "offline"
    print(f"Starting Extract, Transform, Load (ETL) pipeline... ({mode})")
    result = team.start()

    print()
    print(team.render_board())
    print()
    print("--- ETL Pipeline Execution Complete ---")
    print("Final Database Payload:\n", result.result)

    code = exit_code_for(result)
    if code != 0:
        print(
            f"--- ETL Pipeline did NOT produce a payload (workflow status: {result.status}) ---",
            file=sys.stderr,
        )
    if result.error:
        print(f"--- ETL Pipeline Failed --- {result.error}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main(os.environ))
