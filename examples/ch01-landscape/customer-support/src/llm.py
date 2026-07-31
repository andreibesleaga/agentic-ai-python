"""The LLM seam (ch01 customer-support) - the ONE interface between the
supervisor/worker topology and a model.

The seam is deliberately a single method, `complete(system, user) -> str | None`,
and `None` is its whole design:

  - no key                -> :class:`OfflineLlm`, which always returns `None`;
  - key present, call ok  -> :class:`OpenRouterLlm` returns the model's text;
  - key present, call raises (expired key, no network, quota, rate limit)
    -> the SAME `None`.

Every caller therefore has exactly one shape to handle - `answer or <the
deterministic thing>` - and the keyless path is not a second code path bolted on
for tests, it is the fallback the live path degrades into. The supervisor's
deterministic thing is the keyword routing table; a worker's is its templated
reply. Nothing in this module knows what those are: prompts live with the agents
that own them (`routing.py`, `workers.py`), and this file only carries the wire.

Provider and model are the TypeScript original's: OpenRouter's free `auto`
router, reached through the official `openai` SDK (the Vercel AI SDK's
`createOpenAI({ baseURL })` has no Python equivalent, but the wire protocol is
the same one).
"""

from __future__ import annotations

import os
from typing import Protocol

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# The TypeScript original's `freeModel` - OpenRouter picks a free model per call.
DEFAULT_MODEL = "openrouter/auto"

# Routing answers are one word and worker replies are one or two sentences.
MAX_TOKENS = 256

# Attribution headers, verbatim from the TypeScript `openrouter.ts`.
ATTRIBUTION_HEADERS = {
    "HTTP-Referer": "https://github.com/agentic-ai-manuscript",
    "X-Title": "Customer Support Resolution System",
}


def model_name() -> str:
    """Read on each call so tests can set the env without import-order games."""
    return os.environ.get("OPENROUTER_MODEL") or DEFAULT_MODEL


class SupportLlm(Protocol):
    @property
    def live(self) -> bool:
        """True = talking to a real provider; False = the offline stand-in."""
        ...

    def complete(self, system: str, user: str) -> str | None:
        """Model text, or `None` when there is no usable answer."""
        ...


class OfflineLlm:
    """The keyless implementation: no model, no network, no opinion. Returning
    `None` hands every decision back to the deterministic code path."""

    live = False

    def complete(self, system: str, user: str) -> str | None:
        return None


class OpenRouterLlm:
    """The live implementation: one `chat.completions.create` call per turn."""

    live = True

    def __init__(self, api_key: str | None = None) -> None:
        from openai import OpenAI

        self._client = OpenAI(
            api_key=api_key or os.environ.get("OPENROUTER_API_KEY", ""),
            base_url=OPENROUTER_BASE_URL,
            default_headers=ATTRIBUTION_HEADERS,
        )

    def complete(self, system: str, user: str) -> str | None:
        try:
            response = self._client.chat.completions.create(
                model=model_name(),
                max_tokens=MAX_TOKENS,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            )
            text = response.choices[0].message.content or ""
        except Exception:
            # Never crash, never leak the provider's error into the transcript:
            # the caller falls back to its deterministic answer instead.
            return None
        return text.strip() or None


def make_llm() -> SupportLlm:
    """`OpenRouterLlm` when `OPENROUTER_API_KEY` is set, else `OfflineLlm`."""
    if os.environ.get("OPENROUTER_API_KEY"):
        try:
            return OpenRouterLlm()
        except Exception:
            return OfflineLlm()
    return OfflineLlm()
