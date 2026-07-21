"""Shared result shape every archetype run returns (Ch 10 runnable)."""

from __future__ import annotations

from dataclasses import dataclass

from metrics import Metrics
from tickets import Resolution


@dataclass
class ArchetypeResult:
    name: str
    resolutions: list[Resolution]
    # Ticket ids left unresolved (only the blackboard hard-stop produces these).
    unclaimed: list[str]
    metrics: Metrics
