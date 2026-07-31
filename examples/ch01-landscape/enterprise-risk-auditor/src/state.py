"""The shared state the whole audit runs on (port of `lib/types.ts`).

One typed record travels through every stage; each stage returns a *partial*
update that the pipeline's reducer merges in. That is the whole point of the
Chapter 1 state-graph shape: nodes cannot silently desync on field names,
because there is exactly one declared shape and one place that merges into it.

`BaseMessage` from LangChain becomes a two-field :class:`Message` dataclass -
this port has no LangChain dependency and needs nothing else from it.

Named `state.py` rather than `types.py`: this example's `src/` goes on
`sys.path` directly, and a module called `types` would shadow the standard
library's.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Role = Literal["human", "ai"]

Status = Literal[
    "scanning",
    "rag_check",
    "analyzing",
    "awaiting_approval",
    "complete",
    "rejected",
    "error",
]


@dataclass(frozen=True)
class Message:
    role: Role
    content: str


def human(content: str) -> Message:
    return Message("human", content)


def ai(content: str) -> Message:
    return Message("ai", content)


@dataclass
class VendorRiskState:
    """`messages` accumulates (concat reducer); every other field is last-write-wins."""

    vendor_url: str
    vendor_name: str = ""
    messages: list[Message] = field(default_factory=list)
    security_data: str | None = None
    breach_news: str | None = None
    compliance_gaps: list[str] = field(default_factory=list)
    risk_score: int = 0
    status: Status = "scanning"
    approved: bool | None = None
