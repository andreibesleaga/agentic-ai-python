"""The circuit-breaker port. Port of `src/domain/circuit-breaker.ts`."""

from __future__ import annotations

from typing import Protocol


class CircuitBreaker(Protocol):
    def record_success(self) -> None:
        """Note that the upstream answered normally."""
        ...

    def record_failure(self) -> None:
        """Note that the upstream errored or was unreachable."""
        ...

    def is_open(self) -> bool:
        """True while the breaker is tripped and requests must be refused."""
        ...
