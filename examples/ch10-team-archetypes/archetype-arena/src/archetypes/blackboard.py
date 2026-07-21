"""
Peer-to-Peer / Swarm (Blackboard) archetype (Ch 10, §10.1 row 4).

All tickets are posted to a shared board. Each round every specialist bids
`{ticket_id, confidence}` (one LLM call each -- pure coordination); the
speaker-selection rule hands the ticket to the highest-confidence bidder, who
then resolves it. The chapter's "hard to terminate" weakness is made explicit
in code: there is a `MAX_ROUNDS` hard stop, and if a round produces no
confident bid nothing gets claimed -- so a pathological board can burn all
six rounds and still report unclaimed tickets.
"""

from __future__ import annotations

import json
from trace import trace

from agent import Agent, make_agent
from llm import Llm
from metrics import MetricsCollector
from pydantic import BaseModel
from tickets import CATEGORIES, Category, Resolution, Ticket, TicketResolution

from archetypes import ArchetypeResult

MAX_ROUNDS = 6


class Bid(BaseModel):
    ticket_id: str
    confidence: float


SPECIALISTS: list[Category] = list(CATEGORIES)


def _bid_prompt(cat: Category) -> str:
    return (
        f"You are the {cat.upper()} specialist on a shared board. Look at the "
        "open tickets and bid on the ONE you are most confident you should own. "
        "Reply with JSON {ticket_id, confidence} where confidence is 0..1 (0 = not mine)."
    )


def _resolve_prompt(cat: Category) -> str:
    return (
        f"You are the {cat.upper()} specialist. You have claimed a ticket -- "
        "resolve it. Reply with JSON {ticket_id, category, priority, draft_reply}."
    )


async def run_blackboard(
    llm: Llm, tickets: list[Ticket], metrics: MetricsCollector
) -> ArchetypeResult:
    metrics.start()
    bidders: list[tuple[Category, Agent]] = [
        (cat, make_agent(f"{cat}-specialist", _bid_prompt(cat), llm)) for cat in SPECIALISTS
    ]
    resolver_for: dict[Category, Agent] = {
        cat: make_agent(f"{cat}-resolver", _resolve_prompt(cat), llm) for cat in SPECIALISTS
    }

    board: dict[str, Ticket] = {t.id: t for t in tickets}
    resolutions: list[Resolution] = []
    round_no = 0

    while board and round_no < MAX_ROUNDS:
        round_no += 1
        open_tickets = " | ".join(f"{t.id}: {t.text}" for t in board.values())

        # Every specialist bids (pure coordination).
        bids: list[tuple[Category, str, float]] = []
        for cat, agent in bidders:
            b = await agent.ask(f"Open tickets: {open_tickets}", Bid)
            metrics.record(b.usage, "coord", b.calls)
            if b.value.ticket_id in board:
                bids.append((cat, b.value.ticket_id, b.value.confidence))

        # Speaker-selection rule: highest confidence claims -- but only if confident.
        best: tuple[Category, str, float] | None = None
        for cand in bids:
            if best is None or cand[2] > best[2]:
                best = cand

        if best is None or best[2] <= 0:
            trace("blackboard.round", {"round": round_no, "claimed": None, "board": len(board)})
            continue  # no progress this round -- the "hard to terminate" failure mode

        cat, ticket_id, confidence = best
        ticket = board[ticket_id]
        resolver = resolver_for[cat]
        r = await resolver.ask(f"Ticket {ticket.id}: {ticket.text}", TicketResolution)
        metrics.record(r.usage, "resolve", r.calls)
        del board[ticket.id]
        resolutions.append(
            Resolution(
                ticket_id=ticket.id,
                category=r.value.category,
                priority=r.value.priority,
                draft_reply=r.value.draft_reply,
                handled_by=resolver.role,
            )
        )
        metrics.resolve_ticket(ticket.id)
        trace(
            "blackboard.round",
            {"round": round_no, "claimedBy": cat, "ticket": ticket.id, "confidence": confidence},
        )

    metrics.finish()
    return ArchetypeResult(
        name="blackboard",
        resolutions=resolutions,
        unclaimed=list(board.keys()),
        metrics=metrics.snapshot(),
    )


def blackboard_script() -> list[str]:
    """Default offline script: four rounds, each claiming one ticket, board empties."""

    def bid(ticket_id: str, confidence: float) -> str:
        return json.dumps({"ticket_id": ticket_id, "confidence": confidence})

    def res(ticket_id: str, category: str, priority: int, reply: str) -> str:
        return json.dumps(
            {
                "ticket_id": ticket_id,
                "category": category,
                "priority": priority,
                "draft_reply": reply,
            }
        )

    return [
        # Round 1 -- account/T1 wins (0.9)
        bid("T1", 0.9),
        bid("T2", 0.8),
        bid("T3", 0.7),
        bid("T4", 0.6),
        res("T1", "account", 2, "Reset link sent — you'll be back in within minutes."),
        # Round 2 -- tech/T2 wins (0.85)
        bid("T2", 0.1),
        bid("T2", 0.85),
        bid("T3", 0.7),
        bid("T4", 0.6),
        res(
            "T2",
            "technical",
            1,
            "Null in OrderService.summarize after the deploy; patch out today.",
        ),
        # Round 3 -- billing/T3 wins (0.75)
        bid("T3", 0.1),
        bid("T3", 0.2),
        bid("T3", 0.75),
        bid("T4", 0.6),
        res("T3", "billing", 1, "Duplicate charge confirmed and refunded."),
        # Round 4 -- retention/T4 wins (0.7)
        bid("T4", 0.1),
        bid("T4", 0.1),
        bid("T4", 0.1),
        bid("T4", 0.7),
        res(
            "T4",
            "retention",
            1,
            "Export bug escalated and a goodwill credit applied — let's fix this together.",
        ),
    ]


def blackboard_timeout_script(ticket_ids: list[str]) -> list[str]:
    """
    Pathological offline script: every specialist bids confidence 0 every round,
    so nothing is ever claimed. The run burns all `MAX_ROUNDS` and reports every
    ticket as unclaimed -- the "hard to terminate" weakness, made testable.
    """

    def bid(ticket_id: str) -> str:
        return json.dumps({"ticket_id": ticket_id, "confidence": 0})

    out: list[str] = []
    for _ in range(MAX_ROUNDS):
        for i in range(len(SPECIALISTS)):
            out.append(bid(ticket_ids[i % len(ticket_ids)]))
    return out
