"""Test doubles for the four domain ports, plus a stub upstream provider.

Everything the proxy depends on is injected, so nothing here monkeypatches a
module attribute: the fakes simply satisfy the `Protocol`s in `domain/`. The
clock is a callable object with an `advance()` method, which is what lets the
breaker and rate-limiter suites test a 60-second window in microseconds.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

import httpx
from config import Config
from domain.audit_logger import AuditInput
from domain.types import (
    AuditEntry,
    ChatCompletionRequest,
    FirewallVerdict,
    JwtClaims,
    PolicyResult,
)


class FakeClock:
    """Millisecond clock under the test's control. Never the wall clock."""

    def __init__(self, start_ms: float = 0.0) -> None:
        self.now_ms = start_ms

    def __call__(self) -> float:
        return self.now_ms

    def advance(self, milliseconds: float) -> None:
        self.now_ms += milliseconds


class FrozenTimeSource:
    """Wall-clock stand-in for audit timestamps."""

    def __init__(self, moment: datetime | None = None) -> None:
        self.moment = moment or datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.moment


class FakeCircuitBreaker:
    def __init__(self, *, open_: bool = False, calls: list[str] | None = None) -> None:
        self.open_ = open_
        self.calls = calls if calls is not None else []
        self.successes = 0
        self.failures = 0

    def is_open(self) -> bool:
        self.calls.append("cb")
        return self.open_

    def record_success(self) -> None:
        self.successes += 1

    def record_failure(self) -> None:
        self.failures += 1


class FakeFirewall:
    def __init__(
        self,
        verdict: FirewallVerdict | None = None,
        calls: list[str] | None = None,
    ) -> None:
        self.verdict = verdict or FirewallVerdict(allowed=True)
        self.calls = calls if calls is not None else []

    def evaluate(self, request: ChatCompletionRequest) -> FirewallVerdict:
        self.calls.append("firewall")
        return self.verdict


class FakePolicyEngine:
    def __init__(self, result: PolicyResult | None = None, calls: list[str] | None = None) -> None:
        self.result = result or PolicyResult(allowed=True, violations=[])
        self.calls = calls if calls is not None else []

    def evaluate(self, claims: JwtClaims, request: ChatCompletionRequest) -> PolicyResult:
        self.calls.append("policy")
        return self.result


class FakeAuditLogger:
    """Records what it was asked to log instead of writing a file."""

    def __init__(self) -> None:
        self.logged: list[tuple[AuditInput, str]] = []

    def log(self, entry: AuditInput, request_body: str) -> AuditEntry:
        self.logged.append((entry, request_body))
        return AuditEntry(
            id="test-id",
            timestamp="2026-01-01T00:00:00.000Z",
            agent_id=entry.agent_id,
            action=entry.action,
            reason=entry.reason,
            model=entry.model,
            token_count=entry.token_count,
            policy_violations=entry.policy_violations,
            request_hash="abc",
            previous_hash="0" * 64,
            entry_hash="def",
        )


def chat_completion_response(request: httpx.Request) -> httpx.Response:
    """What the stub upstream returns unless a test says otherwise."""
    return httpx.Response(
        200,
        headers={"Content-Type": "application/json"},
        json={
            "id": "chatcmpl-test",
            "object": "chat.completion",
            "choices": [{"message": {"role": "assistant", "content": "Hello from mock!"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        },
    )


class UpstreamStub:
    """A local stand-in for the LLM provider, wired in through `httpx.MockTransport`.

    No socket is opened and no port is bound: the transport short-circuits the
    request inside the process, which is why the integration suite never sleeps
    or polls for readiness.
    """

    def __init__(self, responder: Callable[[httpx.Request], httpx.Response] | None = None) -> None:
        self.responder = responder or chat_completion_response
        self.requests: list[httpx.Request] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.responder(request)

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handle))


def make_config(**overrides: object) -> Config:
    """The TypeScript tests' `makeConfig()` — a valid config with test values."""
    values: dict[str, object] = {
        "port": 8080,
        "upstream_url": "https://api.openai.com",
        "upstream_api_key": "test-key",
        "jwt_secret": "test-secret",
        "policy_file": "./policies.yml",
        "audit_log_file": "./audit.jsonl",
        "agent_tls_terminated": False,
        "audit_log_encrypted_at_rest": False,
        "tls_key_file": None,
        "tls_cert_file": None,
        "circuit_breaker_threshold": 10,
        "circuit_breaker_window_ms": 60_000,
        "rate_limit_max": 60,
        "rate_limit_window_ms": 60_000,
    }
    values.update(overrides)
    return Config(**values)
