"""
Round-Robin / Dispatcher archetype (Ch 10, §10.1 row 3).

A deterministic rotation deals the tickets across a flat pool of identical
generalist workers -- and crucially there is *no LLM in the dispatch step*:
that cheapness is the whole point. Workers run concurrently (`asyncio.gather`)
and share no state, so coordination cost is zero. The trade-off the chapter
names shows up on T4: a generalist with no retention specialisation writes
the weaker answer.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from trace import trace

from agent import Agent, make_agent
from llm import Llm
from metrics import MetricsCollector
from tickets import Resolution, Ticket, TicketResolution

from archetypes import ArchetypeResult

WORKER_PROMPT = (
    "You are a generalist support worker in a flat pool. Resolve whatever ticket "
    "you are handed. Reply with JSON {ticket_id, category, priority, draft_reply}."
)

N_WORKERS = 3


@dataclass(frozen=True)
class Assignment:
    ticket: Ticket
    worker: int


def dispatch(tickets: list[Ticket], worker_count: int = N_WORKERS) -> list[Assignment]:
    """Pure, LLM-free dispatch: ticket i -> worker (i mod worker_count), 0-based."""
    return [Assignment(ticket=t, worker=i % worker_count) for i, t in enumerate(tickets)]


async def run_round_robin(
    llm: Llm, tickets: list[Ticket], metrics: MetricsCollector
) -> ArchetypeResult:
    metrics.start()
    workers: list[Agent] = [
        make_agent(f"worker-{i + 1}", WORKER_PROMPT, llm) for i in range(N_WORKERS)
    ]
    assignments = dispatch(tickets, N_WORKERS)

    async def handle(assignment: Assignment):
        agent = workers[assignment.worker]
        trace("dispatch", {"ticket": assignment.ticket.id, "to": agent.role})
        r = await agent.ask(
            f"Ticket {assignment.ticket.id}: {assignment.ticket.text}", TicketResolution
        )
        return r, assignment.ticket, agent.role

    # Workers run concurrently and share no state.
    settled = await asyncio.gather(*(handle(a) for a in assignments))

    resolutions: list[Resolution] = []
    for r, ticket, role in settled:
        metrics.record(r.usage, "resolve", r.calls)
        resolutions.append(
            Resolution(
                ticket_id=ticket.id,
                category=r.value.category,
                priority=r.value.priority,
                draft_reply=r.value.draft_reply,
                handled_by=role,
            )
        )
        metrics.resolve_ticket(ticket.id)

    metrics.finish()
    return ArchetypeResult(
        name="round-robin", resolutions=resolutions, unclaimed=[], metrics=metrics.snapshot()
    )


def round_robin_script() -> list[str]:
    """Default offline script: one resolution per ticket, in dispatch order."""

    def r(ticket_id: str, category: str, priority: int, reply: str) -> str:
        return json.dumps(
            {
                "ticket_id": ticket_id,
                "category": category,
                "priority": priority,
                "draft_reply": reply,
            }
        )

    return [
        r("T1", "account", 2, "Here's your password reset link — you're all set."),
        r("T2", "technical", 1, "Looks like a 500 on /v2/orders; forwarding to engineering."),
        r("T3", "billing", 1, "I see the duplicate charge; a refund is on its way."),
        # W1 again, generalist -- weaker retention answer (no specialisation): the
        # teachable artifact.
        r("T4", "billing", 2, "I can cancel your account and refund this period if you'd like."),
    ]
