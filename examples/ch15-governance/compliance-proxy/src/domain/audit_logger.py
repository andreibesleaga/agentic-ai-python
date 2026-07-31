"""The audit-logger port. Port of `src/domain/audit-logger.ts`.

`AuditInput` is the half of an `AuditEntry` a caller supplies; the logger fills
in the other half (`id`, `timestamp`, `request_hash`, `previous_hash`,
`entry_hash`) — that split is what keeps the hash chain out of caller hands.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

from domain.types import AuditEntry


@dataclass(frozen=True)
class AuditInput:
    agent_id: str
    action: Literal["forwarded", "blocked"]
    model: str
    policy_violations: list[str] = field(default_factory=list)
    reason: str | None = None
    token_count: int | None = None


class AuditLogger(Protocol):
    def log(self, entry: AuditInput, request_body: str) -> AuditEntry:
        """Append one tamper-evident record and return it."""
        ...
