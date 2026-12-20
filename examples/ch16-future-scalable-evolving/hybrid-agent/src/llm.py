"""Ch16 §16.7.4 — `ctx.llm.propose(goal, prior)`, the one LLM touchpoint.

We ask the OpenRouter model for strict JSON shaped like `Plan`. The
orchestrator then runs the response through :func:`safe_parse_plan`; on
failure the loop simply iterates (manuscript: ``trace.push({rejected:
"schema"})``).

The offline-fallback invariant — the rule every example in this repo follows:

* key present            → a real OpenRouter call;
* key absent             → a deterministic, scripted plan;
* key present but the call raises → the *same* deterministic plan. Never
  crash, never leak the provider error into the trace.

That is what lets the identical demo code run live or fully offline, and what
keeps the test suite keyless.
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlsplit

from config import DEMO_CUSTOMER_ID, OPENROUTER_BASE_URL

MAX_TOKENS = 1024


def openrouter_base_url() -> str:
    """The API address: OPENROUTER_BASE_URL, else OpenRouter.

    The API key goes with every request, so only https is accepted, or plain
    http to this machine (for a local model).
    """
    url = os.environ.get("OPENROUTER_BASE_URL") or OPENROUTER_BASE_URL
    parts = urlsplit(url)
    if parts.scheme == "https" or (
        parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1", "::1"}
    ):
        return url
    raise ValueError("OPENROUTER_BASE_URL must use https, or http to localhost only")


# How many orders the offline plan asks for. Small enough to read in a terminal.
OFFLINE_LIMIT = 3

SYSTEM_PROMPT = """You are the planner of a small hybrid agent. Reply with a JSON object \
that matches the schema:
{ "steps": [
    { "kind": "tool", "tool": "<tool name>", "args": { ... } }
  | { "kind": "exec", "command": "<shell command>" }
] }

Rules:
- Return ONLY valid JSON, no prose, no markdown fences.
- "steps" must contain at least one step.
- Use "tool" for typed MCP tool calls. Use "exec" for sandboxed shell commands.
- Do not invent tool names — only call tools listed in the user message.
- If the goal is already satisfied by the trace, return a single trivial step that prints "done".
"""

TOOL_CATALOG = "Available MCP tools: query_orders({customerId: uuid, limit: int<=50})"


@dataclass(frozen=True)
class PlanProposal:
    """One planner turn."""

    tokens_used: int
    """Tokens consumed by this call, if the provider returned a usage block."""

    candidate: object
    """Parsed JSON, still unvalidated — the orchestrator checks it against `Plan`."""


class LlmClient(Protocol):
    def propose(self, goal: str, prior: object | None = None) -> PlanProposal: ...

    @property
    def live(self) -> bool:
        """True = talking to a real provider; False = deterministic offline planner."""
        ...


def _user_message(goal: str, prior: object | None) -> str:
    lines = [f"Goal: {goal}"]
    if prior:
        lines.append(f"Prior trace: {json.dumps(prior)}")
    lines.append(TOOL_CATALOG)
    return "\n".join(lines)


class OfflineLlm:
    """The deterministic planner: always the same two-step plan.

    One typed MCP tool call plus one sandboxed command, so a keyless run
    exercises both dispatch arms of the orchestrator. Token usage is estimated
    as ``ceil(chars / 4)`` — no randomness, no clock — so budget assertions are
    stable.
    """

    live = False

    def propose(self, goal: str, prior: object | None = None) -> PlanProposal:
        candidate = {
            "steps": [
                {
                    "kind": "tool",
                    "tool": "query_orders",
                    "args": {"customerId": DEMO_CUSTOMER_ID, "limit": OFFLINE_LIMIT},
                },
                {"kind": "exec", "command": "echo done"},
            ]
        }
        return PlanProposal(tokens_used=math.ceil(len(goal) / 4), candidate=candidate)


class OpenRouterLlm:
    """Wraps the `openai` SDK pointed at OpenRouter, in JSON-object mode."""

    live = True

    def __init__(self, api_key: str, model: str) -> None:
        from openai import OpenAI

        self._client = OpenAI(
            api_key=api_key,
            base_url=openrouter_base_url(),
        )
        self._model = model
        self._offline = OfflineLlm()

    def propose(self, goal: str, prior: object | None = None) -> PlanProposal:
        try:
            return self._complete(goal, prior)
        except Exception:
            # Offline-fallback invariant: a failed live call degrades to the
            # exact plan the keyless path returns. The loop keeps its shape.
            return self._offline.propose(goal, prior)

    def _complete(self, goal: str, prior: object | None) -> PlanProposal:
        response = self._client.chat.completions.create(
            model=self._model,
            max_tokens=MAX_TOKENS,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _user_message(goal, prior)},
            ],
        )
        text = response.choices[0].message.content or "{}"
        usage = response.usage
        tokens_used = (getattr(usage, "prompt_tokens", 0) or 0) + (
            getattr(usage, "completion_tokens", 0) or 0
        )

        try:
            candidate: object = json.loads(text)
        except json.JSONDecodeError:
            # Not a fallback case: non-JSON prose is a *model* failure, so we
            # hand the orchestrator something that fails schema validation and
            # let the loop retry, exactly as the TypeScript original does.
            candidate = {"_parseError": text[:200]}

        return PlanProposal(tokens_used=tokens_used, candidate=candidate)


def make_llm(api_key: str | None, model: str) -> LlmClient:
    """Pick the live client when a key is present, the offline planner when not."""
    if api_key:
        return OpenRouterLlm(api_key, model)
    return OfflineLlm()
