"""
Hierarchical / Boss-Worker archetype (Ch 10, §10.1 row 1).

A supervisor LLM classifies each ticket and delegates it to the matching
specialist worker; the worker drafts the reply; the supervisor does a final
QA pass and assembles the batch report. The bottleneck the chapter warns
about is visible directly in the metrics: the supervisor participates in
*every* ticket (a classify + a QA call each), so coordination calls scale
with the workload even though only one worker touches each ticket.
"""

from __future__ import annotations

import json
from trace import trace

from agent import make_agent
from llm import Llm
from metrics import MetricsCollector
from pydantic import BaseModel
from tickets import Category, Resolution, Ticket, TicketResolution

from archetypes import ArchetypeResult


class Classification(BaseModel):
    category: Category
    priority: int


class QaVerdict(BaseModel):
    approved: bool
    notes: str | None = None


# category -> the specialist role that owns it.
SPECIALIST_ROLE: dict[Category, str] = {
    "account": "account-specialist",
    "technical": "tech-specialist",
    "billing": "billing-specialist",
    "retention": "retention-specialist",
}

SPECIALIST_PROMPT: dict[Category, str] = {
    "account": (
        "You are the ACCOUNT specialist. Resolve login/password/access tickets. "
        "Reply with JSON {ticket_id, category, priority, draft_reply}."
    ),
    "technical": (
        "You are the TECHNICAL specialist. Diagnose API/500/stack-trace tickets. "
        "Reply with JSON {ticket_id, category, priority, draft_reply}."
    ),
    "billing": (
        "You are the BILLING specialist. Resolve charges/refund tickets. "
        "Reply with JSON {ticket_id, category, priority, draft_reply}."
    ),
    "retention": (
        "You are the RETENTION specialist. Handle churn/cancellation tickets. "
        "Reply with JSON {ticket_id, category, priority, draft_reply}."
    ),
}

SUPERVISOR_PROMPT = (
    "You are the SUPERVISOR of a support team. Classify the ticket into one of "
    "{account, technical, billing, retention} and set priority 1 (highest)..3. "
    "Reply with JSON {category, priority}."
)

QA_PROMPT = (
    "You are the SUPERVISOR doing a QA pass on a drafted reply. "
    "Reply with JSON {approved: boolean, notes?: string}."
)


async def run_hierarchical(
    llm: Llm, tickets: list[Ticket], metrics: MetricsCollector
) -> ArchetypeResult:
    metrics.start()
    supervisor = make_agent("supervisor", SUPERVISOR_PROMPT, llm)
    qa_agent = make_agent("supervisor-qa", QA_PROMPT, llm)
    resolutions: list[Resolution] = []

    # Supervisor is the serial bottleneck: tickets are processed one at a time.
    for t in tickets:
        cls = await supervisor.ask(f"Ticket {t.id}: {t.text}", Classification)
        metrics.record(cls.usage, "coord", cls.calls)
        category = cls.value.category
        role = SPECIALIST_ROLE[category]
        trace("supervisor.classify", {"ticket": t.id, "category": category, "to": role})

        specialist = make_agent(role, SPECIALIST_PROMPT[category], llm)
        draft = await specialist.ask(
            f"Ticket {t.id}: {t.text}\nCategory: {category}, priority: {cls.value.priority}. "
            "Return the full resolution.",
            TicketResolution,
        )
        metrics.record(draft.usage, "resolve", draft.calls)

        qa = await qa_agent.ask(f"Ticket {t.id} draft: {draft.value.draft_reply}", QaVerdict)
        metrics.record(qa.usage, "coord", qa.calls)
        trace("supervisor.qa", {"ticket": t.id, "approved": qa.value.approved})

        resolutions.append(
            Resolution(
                ticket_id=t.id,
                category=category,
                priority=draft.value.priority,
                draft_reply=draft.value.draft_reply,
                handled_by=role,
            )
        )
        metrics.resolve_ticket(t.id)

    metrics.finish()
    return ArchetypeResult(
        name="hierarchical", resolutions=resolutions, unclaimed=[], metrics=metrics.snapshot()
    )


def hierarchical_script() -> list[str]:
    """Default offline script: per ticket -> classify, specialist draft, QA."""
    plan = [
        {
            "id": "T1",
            "category": "account",
            "priority": 2,
            "reply": "Sent you a password-reset link; you'll be back in shortly.",
        },
        {
            "id": "T2",
            "category": "technical",
            "priority": 1,
            "reply": (
                "Reproduced the 500; null-guarding OrderService.summarize, "
                "patch shipping today."
            ),
        },
        {
            "id": "T3",
            "category": "billing",
            "priority": 1,
            "reply": "Confirmed the duplicate charge; refund issued, 3-5 business days.",
        },
        {
            "id": "T4",
            "category": "retention",
            "priority": 1,
            "reply": (
                "Escalated the export bug to eng and applied a goodwill credit "
                "— let's keep you."
            ),
        },
    ]
    out: list[str] = []
    for p in plan:
        out.append(json.dumps({"category": p["category"], "priority": p["priority"]}))
        out.append(
            json.dumps(
                {
                    "ticket_id": p["id"],
                    "category": p["category"],
                    "priority": p["priority"],
                    "draft_reply": p["reply"],
                }
            )
        )
        out.append(json.dumps({"approved": True}))
    return out
