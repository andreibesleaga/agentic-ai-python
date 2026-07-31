"""The semantic-firewall port. Port of `src/domain/semantic-firewall.ts`."""

from __future__ import annotations

from typing import Protocol

from domain.types import ChatCompletionRequest, FirewallVerdict


class SemanticFirewall(Protocol):
    def evaluate(self, request: ChatCompletionRequest) -> FirewallVerdict:
        """Inspect message content for prompt injection and blocked patterns."""
        ...
