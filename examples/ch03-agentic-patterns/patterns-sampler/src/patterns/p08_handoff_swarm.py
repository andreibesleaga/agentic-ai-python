"""08 - Handoff / Swarm

Scenario: four scripted customer messages crossing domains - a pricing
question (sales) -> "SDK throws E401" (tech) -> "refund my last invoice"
(billing) -> a follow-up that tries to loop tech back in. Each specialist
returns {reply, handoff?} JSON; a shared `SharedState` (running summary +
customer tier) travels with every handoff; handoffs are ANNOUNCED in the
reply; a ping-pong guard blocks handing a customer back to an agent that was
the active agent in either of the previous 2 completed turns - the 4th message
deliberately triggers that guard so the block is observable in the trace.

Mock path: sales answers directly -> sales hands off to tech -> tech answers
-> tech hands off to billing -> billing answers -> billing's attempted
hand-back to tech is blocked by the guard.
"""

from __future__ import annotations

from dataclasses import dataclass

from llm import Llm, LlmRequest, parse_json
from pydantic import BaseModel

from patterns.common import PatternResult, RunOpts, runtime

PING_PONG_WINDOW = 2
MAX_HOPS_PER_TURN = 3


class HandoffReply(BaseModel):
    reply: str
    handoff: str | None = None


@dataclass
class SharedState:
    summary: str
    tier: str


def is_ping_pong_blocked(target: str, turn_history: list[str]) -> bool:
    """True when `target` was the active agent in one of the previous
    PING_PONG_WINDOW completed turns - blocks bouncing a customer back and
    forth between two specialists. Pure."""
    return target in turn_history[-PING_PONG_WINDOW:]


SYSTEMS = {
    "sales": (
        "You are the SALES agent for a developer-tools company. Handle pricing/plan "
        'questions yourself. If the message is a technical error, hand off to "tech"; '
        'if it is a billing/refund matter, hand off to "billing". '
        'Reply ONLY JSON {"reply":string,"handoff":"tech"|"billing"|null}.'
    ),
    "tech": (
        "You are the TECH SUPPORT agent. Resolve technical/API errors yourself. If "
        'the message is really a pricing question, hand off to "sales"; if it is a '
        'billing matter, hand off to "billing". Reply ONLY JSON '
        '{"reply":string,"handoff":"sales"|"billing"|null}.'
    ),
    "billing": (
        "You are the BILLING agent. Resolve invoices/refunds/charges yourself. If the "
        'message is a pricing question, hand off to "sales"; if it is a technical '
        'error, hand off to "tech". Reply ONLY JSON '
        '{"reply":string,"handoff":"sales"|"tech"|null}.'
    ),
}

TURNS = [
    "How much does the Pro plan cost?",
    "My SDK throws E401 on every call.",
    "Please refund my last invoice.",
    "Can you just double check with tech again on that error?",
]

SCRIPT: list[str] = [
    '{"reply":"Our Pro plan is $49/month with unlimited API calls.","handoff":null}',
    '{"reply":"E401 errors are outside sales - let me bring in our tech specialist.",'
    '"handoff":"tech"}',
    '{"reply":"E401 means an invalid or expired API key - regenerate it in your '
    'dashboard and retry.","handoff":null}',
    '{"reply":"Refunds are handled by billing - connecting you now.","handoff":"billing"}',
    '{"reply":"I have refunded the duplicate charge; you will see it in 3-5 business '
    'days.","handoff":null}',
    '{"reply":"Let me just double check with tech again on that error.","handoff":"tech"}',
]


def run(llm: Llm, opts: RunOpts | None = None) -> PatternResult:
    tracer, _clock = runtime(opts)
    state = SharedState(summary="", tier="gold")
    turn_history: list[str] = []
    active_agent = "sales"
    calls = 0
    handoffs = 0
    blocked_attempts = 0

    for turn_n, message in enumerate(TURNS, start=1):
        tracer.trace(f"turn {turn_n}", message)
        current = active_agent
        hops = 0
        final_reply = ""

        while True:
            hops += 1
            user = (
                f"Customer tier: {state.tier}\n"
                f"Prior summary: {state.summary or '(none)'}\n"
                f"Message: {message}"
            )
            res = llm.complete(LlmRequest(system=SYSTEMS[current], user=user, json_mode=True))
            calls += 1
            parsed = parse_json(HandoffReply, res.text)
            if not parsed.ok:
                tracer.trace(f"{current}.error", parsed.error)
                final_reply = f"(error: {parsed.error})"
                break

            reply = parsed.value.reply
            target = parsed.value.handoff

            if target and is_ping_pong_blocked(target, turn_history):
                blocked_attempts += 1
                tracer.trace(
                    "handoff.blocked",
                    {"from": current, "to": target, "reason": "visited within previous 2 turns"},
                )
                target = None  # the guard overrides the model's proposed handoff

            if target:
                handoffs += 1
                tracer.trace("handoff ->", {"from": current, "to": target, "announced": reply})
                state.summary = f"{state.summary} | {current}: {reply}".strip(" |")
                current = target
                if hops >= MAX_HOPS_PER_TURN:
                    final_reply = reply
                    break
                continue

            tracer.trace(f"{current}.reply", reply)
            final_reply = reply
            break

        state.summary = f"{state.summary} | {current}: {final_reply}".strip(" |")
        turn_history.append(current)
        active_agent = current

    chain = " -> ".join(turn_history)
    return PatternResult(
        title="08 - Handoff / Swarm",
        summary=f"chain {chain}; {handoffs} handoff(s), {blocked_attempts} blocked",
        lines=tracer.lines,
        calls=calls,
        data={
            "turnHistory": turn_history,
            "handoffs": handoffs,
            "blockedAttempts": blocked_attempts,
        },
    )
