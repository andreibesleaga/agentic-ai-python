"""The policy-engine port. Port of `src/domain/policy-engine.ts`.

A `Protocol` is Python's structural equivalent of a TypeScript interface: the
`YamlPolicyEngine` in `infrastructure/` satisfies it without inheriting from
anything, and so does a three-line fake in a test.
"""

from __future__ import annotations

from typing import Protocol

from domain.types import ChatCompletionRequest, JwtClaims, PolicyResult


class PolicyEngine(Protocol):
    def evaluate(self, claims: JwtClaims, request: ChatCompletionRequest) -> PolicyResult:
        """Decide whether this agent may make this request."""
        ...
