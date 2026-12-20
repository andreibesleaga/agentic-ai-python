"""Port of `tests/unit/request-pipeline.test.ts`.

Vitest injects `vi.fn()` mocks; here the fakes in `fakes.py` implement the
domain `Protocol`s directly. Same six cases, same assertions — including the
one that matters most: *order*.
"""

from __future__ import annotations

import pytest
from application.request_pipeline import RequestPipeline
from domain.types import ChatCompletionRequest, FirewallVerdict, PolicyResult
from fakes import FakeAuditLogger, FakeCircuitBreaker, FakeFirewall, FakePolicyEngine
from fixtures.jwt_keys import make_test_claims


def make_request() -> ChatCompletionRequest:
    return ChatCompletionRequest.model_validate(
        {"model": "gpt-4o", "messages": [{"role": "user", "content": "Hello"}]}
    )


class Harness:
    """The four collaborators plus the pipeline they are wired into."""

    def __init__(
        self,
        *,
        breaker_open: bool = False,
        verdict: FirewallVerdict | None = None,
        policy_result: PolicyResult | None = None,
    ) -> None:
        self.calls: list[str] = []
        self.circuit_breaker = FakeCircuitBreaker(open_=breaker_open, calls=self.calls)
        self.firewall = FakeFirewall(verdict, calls=self.calls)
        self.policy_engine = FakePolicyEngine(policy_result, calls=self.calls)
        self.audit_logger = FakeAuditLogger()
        self.pipeline = RequestPipeline(
            firewall=self.firewall,
            circuit_breaker=self.circuit_breaker,
            policy_engine=self.policy_engine,
            audit_logger=self.audit_logger,
            content_safety_enabled=True,
        )


@pytest.fixture
def harness() -> Harness:
    return Harness()


def test_forwards_when_all_guards_pass(harness: Harness) -> None:
    result = harness.pipeline.process(make_test_claims(), make_request(), "{}")

    assert result.action == "forwarded"
    assert result.status_code == 200
    assert len(harness.audit_logger.logged) == 1


def test_blocks_with_503_when_circuit_breaker_is_open() -> None:
    harness = Harness(breaker_open=True)
    result = harness.pipeline.process(make_test_claims(), make_request(), "{}")

    assert result.action == "blocked"
    assert result.status_code == 503
    assert "Circuit breaker" in (result.reason or "")
    assert "firewall" not in harness.calls  # short-circuited
    assert len(harness.audit_logger.logged) == 1


def test_blocks_with_403_when_firewall_detects_injection() -> None:
    harness = Harness(
        verdict=FirewallVerdict(allowed=False, reason="Blocked: injection pattern"),
    )
    result = harness.pipeline.process(make_test_claims(), make_request(), "{}")

    assert result.action == "blocked"
    assert result.status_code == 403
    assert "injection" in (result.reason or "")
    assert "policy" not in harness.calls  # short-circuited
    assert len(harness.audit_logger.logged) == 1


def test_blocks_with_403_when_policy_engine_rejects() -> None:
    harness = Harness(
        policy_result=PolicyResult(
            allowed=False,
            violations=["Model not allowed", "PII detected"],
        ),
    )
    result = harness.pipeline.process(make_test_claims(), make_request(), "{}")

    assert result.action == "blocked"
    assert result.status_code == 403
    assert len(result.violations) == 2
    assert len(harness.audit_logger.logged) == 1


def test_respects_guard_order_breaker_firewall_policy(harness: Harness) -> None:
    harness.pipeline.process(make_test_claims(), make_request(), "{}")
    assert harness.calls == ["cb", "firewall", "policy"]


def test_logs_audit_entry_even_when_blocked() -> None:
    harness = Harness(breaker_open=True)
    harness.pipeline.process(make_test_claims(), make_request(), "{}")

    entry, raw_body = harness.audit_logger.logged[0]
    assert entry.action == "blocked"
    assert raw_body == "{}"


def test_skips_the_firewall_when_content_safety_is_disabled() -> None:
    harness = Harness(verdict=FirewallVerdict(allowed=False, reason="would block"))
    harness.pipeline.content_safety_enabled = False

    result = harness.pipeline.process(make_test_claims(), make_request(), "{}")

    assert result.action == "forwarded"
    assert "firewall" not in harness.calls


def test_forwarded_audit_records_the_requested_token_budget(harness: Harness) -> None:
    body = ChatCompletionRequest.model_validate(
        {"model": "gpt-4o", "messages": [], "max_tokens": 256}
    )
    harness.pipeline.process(make_test_claims(), body, "{}")

    entry, _ = harness.audit_logger.logged[0]
    assert entry.token_count == 256
    assert entry.agent_id == "agent-001"


def test_falls_back_to_a_generic_violation_when_the_firewall_gives_no_reason() -> None:
    harness = Harness(verdict=FirewallVerdict(allowed=False))
    result = harness.pipeline.process(make_test_claims(), make_request(), "{}")

    assert result.violations == ["Prompt injection detected"]


def test_adds_the_policy_cap_to_the_forwarded_body_and_its_audit_entry() -> None:
    raw = '{"model":"gpt-4o","messages":[{"role":"user","content":"Hello"}]}'
    harness = Harness(policy_result=PolicyResult(allowed=True, violations=[], max_tokens=50))

    result = harness.pipeline.process(make_test_claims(), make_request(), raw)

    assert result.forward_body is not None
    assert '"max_tokens":50' in result.forward_body
    entry, hashed = harness.audit_logger.logged[0]
    assert hashed == result.forward_body  # the audit hashes what is forwarded
    assert entry.token_count == 50


def test_forwards_the_body_unchanged_when_the_policy_adds_no_cap(harness: Harness) -> None:
    result = harness.pipeline.process(make_test_claims(), make_request(), "{}")

    assert result.forward_body is None
