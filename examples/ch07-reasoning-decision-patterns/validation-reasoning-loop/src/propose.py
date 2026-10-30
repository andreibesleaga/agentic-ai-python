"""The plan proposer - System-1 hypothesis generation for the §7.11 loop.

When `OPENROUTER_API_KEY` is set, a real LLM proposes plans (through the
`llm.py` seam); otherwise a deterministic scripted proposer cycles through three
plans:
  1. invalid   (one step has no evidence at all)
  2. low-score (missing the required "validate-evidence" tool)
  3. valid     (satisfies all gates)

That is what keeps the tests deterministic offline while still demonstrating the
loop's re-proposal behaviour on rejection: the loop always takes exactly three
iterations to converge.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any

from llm import complete_json
from loop import Rejection

SCRIPTED_PLANS: list[dict[str, Any]] = [
    # 1. Invalid - one step has no evidence; the schema gate rejects the plan.
    {
        "steps": [
            {"id": "s1", "tool": "search", "args": {"query": "topic"}, "evidence": ["seed-source"]},
            {"id": "s2", "tool": "draft", "args": {"topic": "topic"}, "evidence": []},
        ]
    },
    # 2. Low-score - skips the required `validate-evidence` tool; scorer rejects.
    {
        "steps": [
            {"id": "s1", "tool": "search", "args": {"query": "topic"}, "evidence": ["seed-source"]},
            {"id": "s2", "tool": "draft", "args": {"topic": "topic"}, "evidence": ["doc-A"]},
        ]
    },
    # 3. Valid - covers required tools, distinct calls, all evidence cited.
    {
        "steps": [
            {"id": "s1", "tool": "search", "args": {"query": "topic"}, "evidence": ["seed-source"]},
            {
                "id": "s2",
                "tool": "validate-evidence",
                "args": {"ids": ["doc-A"]},
                "evidence": ["doc-A"],
            },
            {"id": "s3", "tool": "draft", "args": {"topic": "topic"}, "evidence": ["doc-A"]},
        ]
    },
]

Proposer = Callable[..., Awaitable[Any]]

SYSTEM_PROMPT = """You are a plan proposer. Output a JSON object matching:
{ "steps": [ { "id": string, "tool": string, "args": object, "evidence": string[] (>=1) } ] }
Available tools: search, validate-evidence, draft, execute.
Required tools (must appear): search, validate-evidence.
Every step needs at least one evidence citation. Avoid duplicate tool calls. \
At most one "execute" step."""


def make_scripted_proposer() -> Proposer:
    """A closure over a cursor - each call hands back the next scripted plan,
    wrapping around. Exactly the TypeScript `let i = 0` closure."""
    cursor = 0

    async def propose(goal: str, prior: Rejection | None = None) -> Any:
        nonlocal cursor
        plan = SCRIPTED_PLANS[cursor % len(SCRIPTED_PLANS)]
        cursor += 1
        return plan

    return propose


def make_llm_proposer(*, api_key: str | None = None, model: str | None = None) -> Proposer:
    """The LLM-backed proposer. It holds ONE scripted fallback for its whole
    lifetime, so every fallback (no key, provider error such as a retired model
    ID, unparseable reply, network error) advances the same invalid -> low-score
    -> valid sequence and the loop still converges in 3 iterations. Create one
    proposer per loop run, as with TypeScript `makeLlmProposer`."""
    fallback = make_scripted_proposer()

    async def propose(goal: str, prior: Rejection | None = None) -> Any:
        prior_note = (
            "This is your first attempt."
            if prior is None
            else (
                f"Your previous plan was rejected: {prior.reason}"
                + (f" (step {prior.offending_step_id})" if prior.offending_step_id else "")
                + ". Fix it."
            )
        )
        user = f"Goal: {goal}\n{prior_note}\nReturn ONLY the JSON, no prose."

        text = await complete_json(SYSTEM_PROMPT, user, key=api_key, model=model)
        if text is None:
            return await fallback(goal, prior)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return await fallback(goal, prior)

    return propose
