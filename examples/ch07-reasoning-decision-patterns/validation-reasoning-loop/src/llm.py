"""The LLM seam (ch07 validation-reasoning-loop) - the ONE place this example
talks to a model.

The offline-fallback invariant, in one function:
  - `OPENROUTER_API_KEY` present  -> a real OpenRouter chat completion;
  - key absent                    -> `None`, and the caller runs its deterministic script;
  - key present but the call fails (network, non-2xx, timeout, malformed body)
                                  -> ALSO `None`. Never raises, never leaks the
                                     provider error into the reasoning loop.

That "return None, don't raise" shape is what keeps `propose.py` a two-line
fallback and keeps the whole offline test suite keyless and green.

The transport is `httpx` rather than the `openai` SDK: the TypeScript original
issues a raw `fetch` against `https://openrouter.ai/api/v1/chat/completions`, and
httpx mirrors that request 1:1 (same URL, headers, `response_format`, and
`max_tokens`). `httpx` is already a repo root dependency.
"""

from __future__ import annotations

import os

import httpx

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
# Default model mirrors the TypeScript original; override with OPENROUTER_MODEL.
DEFAULT_MODEL = "~anthropic/claude-haiku-latest"
MAX_TOKENS = 600
TIMEOUT_SECONDS = 30.0


def api_key(explicit: str | None = None) -> str | None:
    """The key, or None when offline. Read from the env on every call so tests
    can monkeypatch without import-order games."""
    return explicit or os.environ.get("OPENROUTER_API_KEY") or None


def model_id(explicit: str | None = None) -> str:
    return explicit or os.environ.get("OPENROUTER_MODEL") or DEFAULT_MODEL


def is_live(explicit: str | None = None) -> bool:
    """True = a real provider call will be attempted; False = deterministic offline."""
    return api_key(explicit) is not None


async def complete_json(
    system: str,
    user: str,
    *,
    key: str | None = None,
    model: str | None = None,
) -> str | None:
    """One JSON-mode completion. Returns the raw response text, or None whenever
    the caller should fall back to its deterministic offline path."""
    resolved_key = api_key(key)
    if resolved_key is None:
        return None

    payload = {
        "model": model_id(model),
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "response_format": {"type": "json_object"},
        "max_tokens": MAX_TOKENS,
    }
    headers = {"content-type": "application/json", "authorization": f"Bearer {resolved_key}"}

    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            res = await client.post(OPENROUTER_URL, json=payload, headers=headers)
            if res.status_code >= 400:
                return None
            body = res.json()
        text = body["choices"][0]["message"]["content"]
        return text.strip() if isinstance(text, str) else None
    except Exception:
        # Any provider failure degrades to the offline path. Deliberately broad:
        # the loop must never crash because a model was unreachable.
        return None
