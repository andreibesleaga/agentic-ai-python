"""06 - Evaluator-Optimizer

Scenario: a tagline for "sparkling water for programmers." Stricter than
Reflection: the generator and evaluator are SEPARATE agents on DIFFERENT model
tiers in live mode (default `flash` generator vs cheap `flash-lite` evaluator).
The evaluator returns itemised rubric scores (<= 8 words, mentions coding, has
humor); threshold = 85. Two must-haves are wired in: oscillation detection
(two consecutive score drops -> stop) and a best-draft fallback.

Mock path: scores 60 -> 78 -> 90 (accept).
"""

from __future__ import annotations

from dataclasses import dataclass

from llm import Llm, LlmRequest, models, parse_json
from pydantic import BaseModel

from patterns.common import PatternResult, RunOpts, runtime


@dataclass
class Attempt:
    text: str
    score: float


class RubricModel(BaseModel):
    concise: bool
    mentionsCoding: bool  # noqa: N815 - keeps parity with the wire-format field name
    humor: bool


class EvalModel(BaseModel):
    score: float
    rubric: RubricModel
    notes: str


THRESHOLD = 85
MAX_ROUNDS = 5


def is_oscillating(scores: list[float]) -> bool:
    """Two consecutive score drops (s[-3] > s[-2] > s[-1]) -> oscillating. Pure."""
    n = len(scores)
    if n < 3:
        return False
    return scores[-1] < scores[-2] < scores[-3]


def best_attempt(attempts: list[Attempt]) -> Attempt:
    """Highest-scoring attempt (best-draft fallback). Pure."""
    if not attempts:
        raise ValueError("best_attempt: none")
    best = attempts[0]
    for attempt in attempts[1:]:
        if attempt.score > best.score:
            best = attempt
    return best


SCRIPT: list[str] = [
    "Refreshing sparkling water crafted for the modern software developer who writes "
    "code daily.",  # gen1 (too long)
    '{"score":60,"rubric":{"concise":false,"mentionsCoding":true,"humor":false},'
    '"notes":"11 words; no humor"}',
    "Debug your thirst.",  # gen2
    '{"score":78,"rubric":{"concise":true,"mentionsCoding":true,"humor":true},'
    '"notes":"punchy but coding link is thin"}',
    "Hydrate. Compile. Repeat.",  # gen3
    '{"score":90,"rubric":{"concise":true,"mentionsCoding":true,"humor":true},'
    '"notes":"3 words, coding pun, playful"}',
]

GEN_SYSTEM = (
    "You are a punchy copywriter. Write ONE tagline for sparkling water aimed at "
    "programmers. Return plain text only."
)
EVAL_SYSTEM = (
    "You are a strict tagline evaluator. Score 0-100 against the rubric: <= 8 words, "
    "mentions coding, has humor. Reply ONLY JSON "
    '{"score":number,"rubric":{"concise":bool,"mentionsCoding":bool,"humor":bool},"notes":string}.'
)


def run(llm: Llm, opts: RunOpts | None = None) -> PatternResult:
    tracer, _clock = runtime(opts)
    attempts: list[Attempt] = []
    feedback = ""
    calls = 0
    stopped_on_oscillation = False

    for round_n in range(1, MAX_ROUNDS + 1):
        gen_user = "Product: sparkling water for programmers." + (
            f" Improve on: {feedback}" if feedback else ""
        )
        draft = llm.complete(
            LlmRequest(system=GEN_SYSTEM, user=gen_user, model=models.default)
        ).text.strip()
        calls += 1
        tracer.trace(f"optimize r{round_n}", draft)

        eval_res = llm.complete(
            LlmRequest(
                system=EVAL_SYSTEM,
                user=f"Tagline: {draft}",
                model=models.small,
                json_mode=True,
            )
        )
        calls += 1
        parsed = parse_json(EvalModel, eval_res.text)
        if not parsed.ok:
            tracer.trace("eval.error", parsed.error)
            break
        attempts.append(Attempt(text=draft, score=parsed.value.score))
        tracer.trace(
            f"evaluate r{round_n}",
            {"score": parsed.value.score, **parsed.value.rubric.model_dump()},
        )

        if parsed.value.score >= THRESHOLD:
            tracer.trace("accept", {"score": parsed.value.score})
            return PatternResult(
                title="06 - Evaluator-Optimizer",
                summary=f'accepted "{draft}" at round {round_n} (score {parsed.value.score})',
                lines=tracer.lines,
                calls=calls,
                data={
                    "final": draft,
                    "attempts": attempts,
                    "accepted": True,
                    "stoppedOnOscillation": False,
                },
            )

        if is_oscillating([a.score for a in attempts]):
            stopped_on_oscillation = True
            tracer.trace("oscillation", "two consecutive drops -> stop")
            break
        feedback = parsed.value.notes

    best = best_attempt(attempts)
    tracer.trace("best-draft", {"score": best.score})
    return PatternResult(
        title="06 - Evaluator-Optimizer",
        summary=f'returned best draft "{best.text}" (score {best.score})',
        lines=tracer.lines,
        calls=calls,
        data={
            "final": best.text,
            "attempts": attempts,
            "accepted": False,
            "stoppedOnOscillation": stopped_on_oscillation,
        },
    )
