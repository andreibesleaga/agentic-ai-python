"""The LLM seam (ch01 enterprise-risk-auditor) - the ONE interface between the
analysis stage and a model.

Two implementations sit behind :class:`RiskLlm`:
  - :class:`OpenAiLlm`: a real `chat.completions` call via the `openai` SDK,
    with the TypeScript original's system prompt and user prompt verbatim.
  - :class:`TemplateLlm`: a deterministic template - no clock, no randomness -
    that writes the same kind of paragraph the model is asked for, scored by a
    transparent rule (base + per-gap weight + a breach-coverage penalty).

:func:`make_llm` picks between them on `OPENAI_API_KEY`; a live call that raises
falls back to the same template, so the audit degrades instead of dying.

Note what the template is *not*: it is not a risk model. It exists so the
pipeline, the score-extraction regex and the approval gate can all be exercised
end to end with no key - which is exactly what a reader cloning this repo gets.
"""

from __future__ import annotations

import os
from typing import Protocol

DEFAULT_MODEL = "gpt-4o"

SYSTEM_PROMPT = (
    "You are a Senior CISO Auditor. Evaluate the vendor risk and provide a "
    "numeric risk score between 0 and 100, where 100 is maximum risk."
)

# The offline scoring rule, spelled out so the number is never mysterious.
BASE_SCORE = 20
GAP_WEIGHT = 12
BREACH_PENALTY = 25

_BREACH_TERMS = ("breach", "leak", "ransomware", "exposed", "incident")
_NEGATIONS = ("no recent", "no known", "no reported", "none found", "no evidence")


def model_name() -> str:
    """Read on each call so tests can monkeypatch env without import-order games."""
    return os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL


def build_prompt(compliance_gaps: list[str], breach_news: str | None) -> str:
    """The TypeScript original's user prompt, character for character."""
    return (
        f"Compliance gaps: {'; '.join(compliance_gaps)}.\n"
        f"Recent breach news: {breach_news or 'None found.'}.\n"
        'Provide the risk score as a plain integer (e.g. "Risk Score: 72") '
        "followed by a brief justification."
    )


def breach_signal(breach_news: str | None) -> bool:
    """True when the coverage looks like an actual incident rather than a
    clean bill of health ("No recent data breaches found" must not score)."""
    text = (breach_news or "").lower()
    if not text or any(negation in text for negation in _NEGATIONS):
        return False
    return any(term in text for term in _BREACH_TERMS)


def template_summary(compliance_gaps: list[str], breach_news: str | None) -> str:
    """The deterministic stand-in for the CISO auditor's paragraph."""
    flagged = breach_signal(breach_news)
    penalty = BREACH_PENALTY if flagged else 0
    score = min(100, BASE_SCORE + GAP_WEIGHT * len(compliance_gaps) + penalty)

    if compliance_gaps:
        gap_line = f"{len(compliance_gaps)} unmet baseline control(s): " + "; ".join(
            compliance_gaps
        )
    else:
        gap_line = "No unmet baseline controls were found in the vendor's security documentation."
    news_line = (
        "Public reporting indicates a security incident, which raises the score."
        if flagged
        else "No credible breach reporting was found in the search results."
    )

    return (
        f"Risk Score: {score}/100. "
        f"{gap_line} {news_line} "
        f"Scored offline from a fixed rule (base {BASE_SCORE} "
        f"+ {GAP_WEIGHT}/gap + {BREACH_PENALTY} if breached), not by a model."
    )


class RiskLlm(Protocol):
    @property
    def live(self) -> bool:
        """True = talking to a real provider; False = deterministic template."""
        ...

    def summarize(self, compliance_gaps: list[str], breach_news: str | None) -> str: ...


class TemplateLlm:
    """Offline implementation - the whole reason this example runs keyless."""

    live = False

    def summarize(self, compliance_gaps: list[str], breach_news: str | None) -> str:
        return template_summary(compliance_gaps, breach_news)


class OpenAiLlm:
    """Live implementation: `openai` SDK, one `chat.completions.create` call."""

    live = True

    def __init__(self, api_key: str | None = None) -> None:
        from openai import OpenAI

        self._client = OpenAI(api_key=api_key or os.environ.get("OPENAI_API_KEY", ""))

    def summarize(self, compliance_gaps: list[str], breach_news: str | None) -> str:
        try:
            response = self._client.chat.completions.create(
                model=model_name(),
                max_tokens=512,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": build_prompt(compliance_gaps, breach_news)},
                ],
            )
            text = response.choices[0].message.content or ""
        except Exception:
            return template_summary(compliance_gaps, breach_news)
        return text or template_summary(compliance_gaps, breach_news)


def make_llm() -> RiskLlm:
    """`OpenAiLlm` when `OPENAI_API_KEY` is set, else `TemplateLlm`."""
    if os.environ.get("OPENAI_API_KEY"):
        try:
            return OpenAiLlm()
        except Exception:
            return TemplateLlm()
    return TemplateLlm()
