"""02 - Reflection

Scenario: write a 2-sentence product blurb for a TypeScript ORM. A generator
drafts; a critic (same model, second hat) scores it as JSON {score, notes}
against an itemised 3-point rubric (mentions type-safety, at most 40 words,
none of a cliche blocklist). Loop cap = 3 passes; if the cap is hit without
crossing the threshold, fall back to the best-of-N draft.

Mock path: draft-1 -> score 55 + notes -> draft-2 -> score 92 -> return draft-2.
"""

from __future__ import annotations

from dataclasses import dataclass

from llm import Llm, LlmRequest, parse_json
from pydantic import BaseModel, Field

from patterns.common import PatternResult, RunOpts, runtime


@dataclass
class Draft:
    text: str
    score: float


class CritiqueModel(BaseModel):
    score: float = Field(ge=0, le=100)
    notes: str


THRESHOLD = 85
MAX_PASSES = 3
CLICHES = ["game-changer", "cutting-edge", "revolutionary", "seamless", "buttery-smooth"]


def best_of(drafts: list[Draft]) -> Draft:
    """best-of-N fallback: the highest-scoring draft seen. Pure."""
    if not drafts:
        raise ValueError("best_of: no drafts")
    best = drafts[0]
    for draft in drafts[1:]:
        if draft.score > best.score:
            best = draft
    return best


SCRIPT: list[str] = [
    # draft-1 -- too long, contains a cliche
    "Our seamless TypeScript ORM is a game-changer that revolutionises data access "
    "for teams building ambitious applications at scale everywhere.",
    # critic-1
    '{"score":55,"notes":"over 40 words; uses cliches (seamless, game-changer); '
    'does not name type-safety"}',
    # draft-2 -- tight, type-safe, no cliches
    "A type-safe TypeScript ORM with fully inferred queries. Catch schema mistakes "
    "at compile time, not in production.",
    # critic-2
    '{"score":92,"notes":"mentions type-safety, 20 words, no cliches"}',
]

GEN_SYSTEM = (
    "You write concise developer marketing copy. Write a 2-sentence product blurb. "
    "Return plain text only."
)
CRITIC_SYSTEM = (
    "You are a strict copy critic. Score the blurb 0-100 against this rubric: "
    "(1) explicitly mentions type-safety, (2) at most 40 words, (3) none of these "
    f"cliches: {', '.join(CLICHES)}. "
    'Reply ONLY JSON {"score":number,"notes":string}.'
)


def run(llm: Llm, opts: RunOpts | None = None) -> PatternResult:
    tracer, _clock = runtime(opts)
    task = "Write a 2-sentence blurb for a new type-safe TypeScript ORM."
    drafts: list[Draft] = []
    critique = ""
    calls = 0

    for pass_n in range(1, MAX_PASSES + 1):
        gen_user = f"Task: {task}\n" + (
            f"Fix these problems from the last draft: {critique}" if critique else "First draft."
        )
        draft = llm.complete(LlmRequest(system=GEN_SYSTEM, user=gen_user)).text.strip()
        calls += 1
        tracer.trace(f"generate p{pass_n}", draft)

        crit = llm.complete(
            LlmRequest(system=CRITIC_SYSTEM, user=f"Blurb: {draft}", json_mode=True)
        )
        calls += 1
        parsed = parse_json(CritiqueModel, crit.text)
        if not parsed.ok:
            tracer.trace("critic.error", parsed.error)
            break
        drafts.append(Draft(text=draft, score=parsed.value.score))
        tracer.trace(f"critique p{pass_n}", parsed.value.model_dump())

        if parsed.value.score >= THRESHOLD:
            tracer.trace("accept", {"score": parsed.value.score})
            return PatternResult(
                title="02 - Reflection",
                summary=f"accepted at pass {pass_n}, score {parsed.value.score}",
                lines=tracer.lines,
                calls=calls,
                data={"final": draft, "drafts": drafts, "hitThreshold": True},
            )
        critique = parsed.value.notes

    best = best_of(drafts)
    tracer.trace("best-of-N", {"score": best.score})
    return PatternResult(
        title="02 - Reflection",
        summary=f"cap hit; returned best-of-N (score {best.score})",
        lines=tracer.lines,
        calls=calls,
        data={"final": best.text, "drafts": drafts, "hitThreshold": False},
    )
