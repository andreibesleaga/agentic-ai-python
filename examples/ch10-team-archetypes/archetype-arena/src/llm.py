"""
The LLM seam (Ch 10 runnable) -- the single boundary between the archetypes
and the model. Keeping it this thin is what makes offline determinism
trivial: `MockLlm` is a plain ordered queue of canned strings.

Structured outputs are JSON-in-text, parsed and pydantic-validated at the
boundary (see `agent.py`), not native tool-calling -- one less API surface,
and the mock stays a string queue. Vendored copy of the same seam used by
`ch03-agentic-patterns/patterns-sampler` -- each example is self-contained
(the repo's vendoring convention, mirroring ch07's buffer).
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlsplit

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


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


# Model tiers -- all overridable via env, defaulting to OpenRouter rolling aliases.
MODEL = os.environ.get("OPENROUTER_MODEL", "~google/gemini-flash-latest")
MODEL_SMALL = os.environ.get("OPENROUTER_MODEL_SMALL", "~anthropic/claude-haiku-latest")
MODEL_FRONTIER = os.environ.get("OPENROUTER_MODEL_FRONTIER", "~google/gemini-pro-latest")


@dataclass
class LlmRequest:
    system: str
    user: str
    model: str | None = None
    json_mode: bool = False


@dataclass
class Usage:
    prompt_tokens: int
    completion_tokens: int


@dataclass
class LlmResponse:
    text: str
    usage: Usage


class Llm(Protocol):
    """The one seam every archetype/agent talks to."""

    live: bool

    async def complete(self, req: LlmRequest) -> LlmResponse: ...


def estimate_tokens(text: str) -> int:
    """Deterministic token estimate for the mock: ~4 characters per token."""
    return math.ceil(len(text) / 4) if text else 0


class OpenRouterLlm:
    """Live LLM: the `openai` SDK pointed at OpenRouter's OpenAI-compatible API."""

    live = True

    def __init__(self, api_key: str) -> None:
        from openai import OpenAI

        self._client = OpenAI(
            api_key=api_key,
            base_url=openrouter_base_url(),
        )

    async def complete(self, req: LlmRequest) -> LlmResponse:
        import asyncio

        def _call():
            kwargs: dict = {}
            if req.json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            return self._client.chat.completions.create(
                model=req.model or MODEL,
                max_tokens=1024,
                messages=[
                    {"role": "system", "content": req.system},
                    {"role": "user", "content": req.user},
                ],
                **kwargs,
            )

        resp = await asyncio.to_thread(_call)
        choice = resp.choices[0]
        text = choice.message.content or ""
        usage = resp.usage
        prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
        completion_tokens = getattr(usage, "completion_tokens", 0) or 0
        return LlmResponse(
            text=text,
            usage=Usage(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens),
        )


class MockLlm:
    """
    Offline LLM: an ordered script of canned responses. Each `complete()` pops
    the next one; if the script runs dry it raises a clear error -- a drained
    script is a test bug, never silent wrong behaviour.
    """

    live = False

    def __init__(self, script: list[str]) -> None:
        self._script = list(script)

    async def complete(self, req: LlmRequest) -> LlmResponse:
        if not self._script:
            raise RuntimeError(
                "MockLlm script drained: no scripted response for the next request. "
                "The script is out of sync with the code path under test."
            )
        text = self._script.pop(0)
        return LlmResponse(
            text=text,
            usage=Usage(
                prompt_tokens=estimate_tokens(req.system + req.user),
                completion_tokens=estimate_tokens(text),
            ),
        )


def make_llm(script: list[str]) -> Llm:
    """
    The selection point: a live `OpenRouterLlm` when `OPENROUTER_API_KEY` is
    set, otherwise a `MockLlm` driven by the caller's script. Every archetype
    module exports its own script, so an offline run is fully deterministic.
    """
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if api_key:
        return OpenRouterLlm(api_key)
    return MockLlm(script)
