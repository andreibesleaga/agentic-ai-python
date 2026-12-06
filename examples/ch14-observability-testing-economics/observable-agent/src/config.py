"""Ch14 §14.9 — hard guardrails and the model trio.

Direct port of the TypeScript `src/config.ts`. The numeric constants come
straight from the manuscript PRD (§14.9.1) and are reproduced here unchanged:
they are the whole point of the example, so nothing about them is "tuned" for
Python.

Model ids default to OpenRouter free-tier-friendly choices but are overridable
via env so a reader can swap them without editing source. Like the TypeScript
original they are read **once at import time** — the constants, not accessor
functions, are what `agent.py` and the tests compare against.
"""

from __future__ import annotations

import os

MAX_TOKENS = 50_000
MAX_ITERATIONS = 8
MAX_WALL_CLOCK_MS = 30_000
DEGRADE_AT = 0.75

# OpenAI-compatible base URL (path includes `/api/v1`). The `openai` SDK
# appends `/chat/completions` etc. — hits OpenRouter's OpenAI-shaped surface.
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# Anthropic-compatible base URL — note the missing `/v1`. The `anthropic` SDK
# appends its own `/v1/messages`, so we point at `/api` and the SDK fills in
# the rest, hitting OpenRouter's `/api/v1/messages` endpoint.
OPENROUTER_ANTHROPIC_BASE_URL = "https://openrouter.ai/api"

PRIMARY_MODEL = os.environ.get("OPENROUTER_MODEL_PRIMARY", "~google/gemini-flash-latest")
SMALL_MODEL = os.environ.get("OPENROUTER_MODEL_SMALL", "~anthropic/claude-haiku-latest")
VERIFIER_MODEL = os.environ.get("OPENROUTER_MODEL_VERIFIER", "~openai/gpt-mini-latest")


def has_api_key() -> bool:
    """True when a real OpenRouter key is present.

    This is the switch behind the offline-fallback invariant in `llm.py`: no
    key means every model call is served by a deterministic local stub instead
    of the network. The TypeScript original has no offline mode and simply
    throws; this repo's keyless-green rule requires one.
    """
    return bool(os.environ.get("OPENROUTER_API_KEY"))


def get_api_key() -> str:
    """The TypeScript `getApiKey()`, verbatim in behaviour: raise when unset.

    Only the *live* client constructors call this; the factory in `llm.py`
    checks :func:`has_api_key` first, so a keyless run never reaches here.
    """
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set. Export it or copy .env.example to .env "
            "and fill it in."
        )
    return key
