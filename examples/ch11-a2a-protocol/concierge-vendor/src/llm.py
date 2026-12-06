"""The LLM seam (ch11 concierge-vendor) — the ONE place a model is called.

Port of the TypeScript `src/llm.ts`, and the canonical shape of this repo's
**offline-fallback invariant**:

  - key absent                       → deterministic template summary;
  - key present                      → real OpenRouter call;
  - key present but the call raises  → the *same* deterministic template, never
    a crash, never a leaked provider error.

The third arm is the one that matters in an A2A server: the Vendor owes the
Concierge a well-formed Artifact on every request. A transport hiccup inside
the text-generation step must degrade the *prose*, not the protocol.

Like the TypeScript original this module speaks HTTP to OpenRouter directly
(there, `fetch`; here, `urllib.request`) rather than through the `openai` SDK.
That keeps the example's headline property intact: **zero runtime dependencies,
every byte on the wire readable in this repo.**

The network call is injectable (`complete=`) so all three arms of the invariant
are testable with no key, no monkeypatching and no network.
"""

from __future__ import annotations

import json
import os
import urllib.request
from collections.abc import Callable
from typing import TypedDict

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "~anthropic/claude-haiku-latest"
MAX_TOKENS = 60
REQUEST_TIMEOUT_SECONDS = 30


class InventoryFacts(TypedDict):
    """The deterministic facts the executor reports. This dict is also the
    payload of the Artifact's `data` Part, so the keys are the wire keys."""

    productId: str
    inStock: int
    leadTimeDays: int


#: (api_key, model, prompt) -> generated text. The seam a test replaces.
CompletionCall = Callable[[str, str, str], str]

#: (facts) -> one-sentence summary. What the Vendor's executor depends on.
Summarizer = Callable[[InventoryFacts], str]


def template_summary(facts: InventoryFacts) -> str:
    """The deterministic fallback — identical string to `templateSummary()`."""
    return (
        f"Stock for {facts['productId']}: {facts['inStock']} units, "
        f"{facts['leadTimeDays']}-day lead time."
    )


def build_prompt(facts: InventoryFacts) -> str:
    """Verbatim port of the prompt in `llm.ts`."""
    return (
        f"Write one short sentence reporting inventory for product {facts['productId']}: "
        f"{facts['inStock']} units in stock, {facts['leadTimeDays']}-day lead time. "
        f"Tone: matter-of-fact supply-chain agent. No preamble, no quotes."
    )


def post_chat_completion(api_key: str, model: str, prompt: str) -> str:
    """One OpenRouter chat completion over stdlib HTTP. Returns "" on a
    non-2xx status or a body without usable content; raises on transport
    failures (the caller turns both outcomes into the template)."""
    payload = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": MAX_TOKENS,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        OPENROUTER_URL,
        data=payload,
        method="POST",
        headers={"content-type": "application/json", "authorization": f"Bearer {api_key}"},
    )
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        body = json.loads(response.read().decode("utf-8"))
    choices = body.get("choices") or []
    if not choices:
        return ""
    return (choices[0].get("message") or {}).get("content") or ""


def summarize_inventory(
    facts: InventoryFacts,
    *,
    api_key: str | None = None,
    model: str | None = None,
    complete: CompletionCall = post_chat_completion,
) -> str:
    """Return a one-sentence inventory summary. Never raises.

    `api_key`/`model` default to the environment (`OPENROUTER_API_KEY`,
    `OPENROUTER_MODEL`) exactly as the TypeScript original reads `process.env`;
    passing them explicitly is what the entry point and the tests do.
    """
    key = api_key if api_key is not None else os.environ.get("OPENROUTER_API_KEY")
    if not key:
        return template_summary(facts)

    chosen_model = model or os.environ.get("OPENROUTER_MODEL") or DEFAULT_MODEL
    try:
        text = complete(key, chosen_model, build_prompt(facts)).strip()
    except Exception:
        # Third arm of the invariant: a provider/transport error degrades the
        # prose, never the Artifact and never the protocol.
        return template_summary(facts)
    return text or template_summary(facts)
