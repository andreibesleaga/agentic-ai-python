"""The LLM seam (ch12 enterprise-telemetry) - the one place this example talks
to a model.

An MCP tool must never fail because of a flaky network call, so this module has
exactly one contract, in three cases:

  - no `OPENROUTER_API_KEY`  -> :func:`template_summary`, deterministic;
  - key set, call succeeds   -> the model's one-sentence summary;
  - key set, call raises     -> :func:`template_summary` again, never an exception.

Ported from the TypeScript `src/llm.ts`, which called OpenRouter with `fetch`.
Python uses the `openai` SDK pointed at OpenRouter's base URL - the same
provider, the same default model, one less hand-rolled HTTP client.
"""

from __future__ import annotations

import os

from data import TelemetryFacts

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "~anthropic/claude-haiku-latest"
MAX_TOKENS = 80


def template_summary(facts: TelemetryFacts) -> str:
    """The deterministic fallback. Offline runs and every offline test assert on
    exactly this string, so it takes no clock and no randomness."""
    return (
        f"Customer {facts.customerId} is on the {facts.plan} plan "
        f"with {facts.activeSeats} active seats."
    )


def build_prompt(facts: TelemetryFacts) -> str:
    billing = ""
    if facts.billing is not None:
        billing = f" Billing: {facts.billing.mrr} {facts.billing.currency} MRR."
    return (
        "Write one short factual sentence summarising this customer's telemetry. "
        f"Customer ID: {facts.customerId}. Plan: {facts.plan}. "
        f"Active seats: {facts.activeSeats}. Last seen: {facts.lastSeenAt}."
        f"{billing} No preamble, no quotes."
    )


async def summarize_telemetry(facts: TelemetryFacts) -> str:
    """Live summary when a key is present, deterministic template otherwise."""
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        return template_summary(facts)

    try:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=api_key, base_url=OPENROUTER_BASE_URL)
        response = await client.chat.completions.create(
            model=os.environ.get("OPENROUTER_MODEL") or DEFAULT_MODEL,
            max_tokens=MAX_TOKENS,
            messages=[{"role": "user", "content": build_prompt(facts)}],
        )
        text = (response.choices[0].message.content or "").strip()
    except Exception:
        # Any provider/network failure degrades to the template - the tool call
        # still succeeds, which is the whole point of this seam.
        return template_summary(facts)

    return text or template_summary(facts)
