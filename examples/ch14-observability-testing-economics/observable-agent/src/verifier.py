"""Ch14 §14.6 / §14.9 — the Verifier Agent.

Direct port of the TypeScript `src/verifier.ts`.

"Different family on purpose" (§14.6.2, Byzantine consensus) is anchored at two
layers: a different SDK (`anthropic` vs. the agent's `openai`) and a different
model family on OpenRouter (`~openai/gpt-mini-latest` by default while the primary
loop runs a Gemini Flash model). A checker that shares its failure modes
with the thing it checks is not a check.

The verdict parsing is deliberately total: PASS, `REJECT: <reason>`, anything
else, and an empty body all produce a `VerifierVerdict` — a misbehaving
verifier degrades to a deterministic reject, it never raises.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from config import VERIFIER_MODEL
from instrument import get_tracer
from llm import VerifierClient, make_verifier_client

_REJECT_PREFIX = re.compile(r"^REJECT:\s*", re.IGNORECASE)


@dataclass
class VerifierVerdict:
    pass_: bool  # TypeScript `pass` — a reserved word in Python.
    reason: str


def verify(
    goal: str, candidate: str, client: VerifierClient | None = None
) -> VerifierVerdict:
    """Grade `candidate` against `goal`. Returns a verdict, never raises."""
    client = client if client is not None else make_verifier_client()
    tracer = get_tracer("agent")
    with tracer.start_as_current_span("verifier.check") as span:
        span.set_attribute("gen_ai.system", "openrouter")
        span.set_attribute("gen_ai.operation.name", "chat")
        span.set_attribute("gen_ai.request.model", VERIFIER_MODEL)

        response = client.messages.create(
            model=VERIFIER_MODEL,
            max_tokens=200,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Goal: {goal}\n"
                        f"Candidate: {candidate}\n"
                        f"Reply ONLY 'PASS' or 'REJECT: <reason>'."
                    ),
                }
            ],
        )

        block = next(
            (c for c in response.content if getattr(c, "type", None) == "text"), None
        )
        text = (getattr(block, "text", "") or "").strip()

        if text.startswith("PASS"):
            span.set_attribute("verifier.verdict", "pass")
            return VerifierVerdict(pass_=True, reason="verifier-pass")

        reason = _REJECT_PREFIX.sub("", text) or "empty"
        span.set_attribute("verifier.verdict", "reject")
        span.set_attribute("verifier.reason", reason)
        return VerifierVerdict(pass_=False, reason=reason)
