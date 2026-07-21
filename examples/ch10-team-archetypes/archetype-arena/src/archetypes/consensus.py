"""
Consensus / Voting archetype (Ch 10, §10.1 row 2).

Three generalist agents independently propose a full `TicketResolution` for
each ticket; a majority vote on the *category* decides, and the winning
proposer's reply is used. A 3-way split (no majority) is broken by a single
moderator call. The chapter's stated weakness -- ~3x the token cost -- is not
asserted in prose here, it simply falls out of the metrics: three resolution
calls per ticket instead of one.

Proposals fan out via `asyncio.gather`, mirroring the round-robin dispatch.
"""

from __future__ import annotations

import asyncio
import json
from trace import trace

from agent import Agent, make_agent
from llm import Llm
from metrics import MetricsCollector
from pydantic import BaseModel
from tickets import Category, Resolution, Ticket, TicketResolution

from archetypes import ArchetypeResult


class Moderation(BaseModel):
    category: Category


def tally_vote(categories: list[Category]) -> tuple[Category | None, dict[str, int]]:
    """Pure vote tally: a category wins only with a strict plurality; a full split ties."""
    counts: dict[str, int] = {}
    for c in categories:
        counts[c] = counts.get(c, 0) + 1
    max_count = 0
    leaders: list[Category] = []
    for c in categories:
        n = counts[c]
        if n > max_count:
            max_count = n
            leaders = [c]
        elif n == max_count and c not in leaders:
            leaders.append(c)
    winner = leaders[0] if len(leaders) == 1 else None
    return winner, counts


GENERALIST_PROMPT = (
    "You are a generalist support agent. Independently resolve the ticket: pick a "
    "category from {account, technical, billing, retention}, a priority 1..3, and "
    "draft a reply. Reply with JSON {ticket_id, category, priority, draft_reply}."
)

MODERATOR_PROMPT = (
    "You are the moderator. The panel split three ways with no majority. Pick the "
    "single best category from the candidates. Reply with JSON {category}."
)

N_VOTERS = 3


async def run_consensus(
    llm: Llm, tickets: list[Ticket], metrics: MetricsCollector
) -> ArchetypeResult:
    metrics.start()
    voters: list[Agent] = [
        make_agent(f"generalist-{i + 1}", GENERALIST_PROMPT, llm) for i in range(N_VOTERS)
    ]
    moderator = make_agent("moderator", MODERATOR_PROMPT, llm)
    resolutions: list[Resolution] = []

    for t in tickets:
        async def propose(voter: Agent, ticket: Ticket = t):
            p = await voter.ask(f"Ticket {ticket.id}: {ticket.text}", TicketResolution)
            return voter, p

        settled = await asyncio.gather(*(propose(v) for v in voters))
        proposals: list[Resolution] = []
        for voter, p in settled:
            metrics.record(p.usage, "resolve", p.calls)
            proposals.append(
                Resolution(
                    ticket_id=t.id,
                    category=p.value.category,
                    priority=p.value.priority,
                    draft_reply=p.value.draft_reply,
                    handled_by=voter.role,
                )
            )

        winning_category, counts = tally_vote([p.category for p in proposals])

        if winning_category is None:
            candidates = ", ".join(dict.fromkeys(p.category for p in proposals))
            m = await moderator.ask(f"Ticket {t.id} split between: {candidates}", Moderation)
            metrics.record(m.usage, "coord", m.calls)
            winning_category = m.value.category
            trace("consensus.moderate", {"ticket": t.id, "pick": winning_category})
        else:
            trace(
                "consensus.vote",
                {"ticket": t.id, "winner": winning_category, "counts": counts},
            )

        winner = next(
            (p for p in proposals if p.category == winning_category), proposals[0]
        )
        resolutions.append(
            Resolution(
                ticket_id=t.id,
                category=winning_category,
                priority=winner.priority,
                draft_reply=winner.draft_reply,
                handled_by=winner.handled_by,
            )
        )
        metrics.resolve_ticket(t.id)

    metrics.finish()
    return ArchetypeResult(
        name="consensus", resolutions=resolutions, unclaimed=[], metrics=metrics.snapshot()
    )


def consensus_script() -> list[str]:
    """Default offline script: three proposals per ticket, clear majorities."""

    def proposal(ticket_id: str, category: str, priority: int, reply: str) -> str:
        return json.dumps(
            {
                "ticket_id": ticket_id,
                "category": category,
                "priority": priority,
                "draft_reply": reply,
            }
        )

    return [
        # T1 -- 3-0 account
        proposal("T1", "account", 2, "Reset link sent; you'll be logged in again shortly."),
        proposal("T1", "account", 2, "Password reset triggered — check your inbox."),
        proposal("T1", "account", 3, "Follow the reset email to regain access."),
        # T2 -- 3-0 technical
        proposal(
            "T2", "technical", 1, "The 500 is a null OrderService.summarize; fix in progress."
        ),
        proposal("T2", "technical", 1, "Regression from the deploy; patch shipping today."),
        proposal("T2", "technical", 2, "Confirmed the stack trace; hot-fixing the null path."),
        # T3 -- 3-0 billing
        proposal("T3", "billing", 1, "Duplicate charge confirmed; refund issued."),
        proposal("T3", "billing", 1, "Refunding the second charge now, 3-5 days."),
        proposal("T3", "billing", 2, "Second charge reversed; sorry for the trouble."),
        # T4 -- 2-1 (retention wins over billing) -- the contested ticket
        proposal(
            "T4",
            "retention",
            1,
            "We hear you — export bug escalated and a credit applied. Stay?",
        ),
        proposal(
            "T4", "retention", 1, "Cancelling this bug to eng now; here's a goodwill credit."
        ),
        proposal("T4", "billing", 2, "I can process the cancellation and prorate the refund."),
    ]


def consensus_tie_script(ticket: Ticket) -> list[str]:
    """A 3-way split (each voter proposes a different category) + a moderator pick."""

    def proposal(category: str, priority: int, reply: str) -> str:
        return json.dumps(
            {
                "ticket_id": ticket.id,
                "category": category,
                "priority": priority,
                "draft_reply": reply,
            }
        )

    return [
        proposal("account", 2, "Reply A"),
        proposal("technical", 2, "Reply B"),
        proposal("billing", 2, "Reply C"),
        json.dumps({"category": "technical"}),
    ]
