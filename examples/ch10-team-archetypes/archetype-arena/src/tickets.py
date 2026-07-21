"""
The shared workload (Ch 10 - "no archetype dominates").

Four support tickets, each chosen so a different archetype gets to shine:
a trivial one (round-robin's throughput), a hard technical one
(hierarchical's specialisation), a clear-cut billing one, and a contested
retention-vs-bug judgment call (consensus's accuracy under dispute).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Category = Literal["account", "technical", "billing", "retention"]

# The four canonical categories a resolution can be filed under.
CATEGORIES: tuple[Category, ...] = ("account", "technical", "billing", "retention")


@dataclass(frozen=True)
class Ticket:
    id: str
    text: str


class TicketResolution(BaseModel):
    """The contract every archetype must produce for every ticket it resolves."""

    ticket_id: str
    category: Category
    priority: Literal[1, 2, 3]
    draft_reply: str = Field(min_length=1)

    @field_validator("priority", mode="before")
    @classmethod
    def _coerce_priority(cls, v: object) -> object:
        # Live models occasionally stringify numbers ("2"); Literal doesn't
        # coerce, so normalise digit-strings at the boundary.
        if isinstance(v, str) and v.strip().isdigit():
            return int(v.strip())
        return v


class Resolution(TicketResolution):
    """A resolved ticket plus which worker/role produced it (for trace/asserts)."""

    handled_by: str


TICKETS: list[Ticket] = [
    Ticket(id="T1", text="I forgot my password, can't log in."),
    Ticket(
        id="T2",
        text=(
            "GET /v2/orders returns 500 since yesterday's deploy, here's the stack "
            "trace: TypeError: cannot read 'total' of undefined at "
            "OrderService.summarize."
        ),
    ),
    Ticket(id="T3", text="I was charged twice this month — refund the duplicate."),
    Ticket(
        id="T4",
        text="Your product is terrible; cancelling unless you fix the export bug this week.",
    ),
]

# Expected "ground-truth" category per ticket -- used by trace/notes, not asserts.
EXPECTED_CATEGORY: dict[str, Category] = {
    "T1": "account",
    "T2": "technical",
    "T3": "billing",
    "T4": "retention",
}
