"""Port of `tests/unit/yaml-policy-engine.test.ts`.

Driven by the same `tests/fixtures/policies.yml` as the TypeScript suite — the
file is copied across byte for byte.
"""

from __future__ import annotations

from typing import Any

from domain.types import ChatCompletionRequest
from fixtures.jwt_keys import FIXTURE_POLICY, make_test_claims
from infrastructure.yaml_policy_engine import YamlPolicyEngine, load_policy_file

engine = YamlPolicyEngine(load_policy_file(FIXTURE_POLICY))


def make_request(**overrides: Any) -> ChatCompletionRequest:
    payload: dict[str, Any] = {
        "model": "gpt-4o",
        "messages": [{"role": "user", "content": "Hello"}],
    }
    payload.update(overrides)
    return ChatCompletionRequest.model_validate(payload)


def test_allows_valid_request_matching_role_permissions() -> None:
    result = engine.evaluate(make_test_claims(roles=["researcher"]), make_request())
    assert result.allowed is True
    assert result.violations == []


def test_rejects_model_not_in_role_allowlist() -> None:
    claims = make_test_claims(roles=["writer"])
    result = engine.evaluate(claims, make_request(model="gpt-4o"))
    assert result.allowed is False
    assert "Model" in result.violations[0]
    assert "not allowed" in result.violations[0]


def test_rejects_max_tokens_exceeding_role_limit() -> None:
    claims = make_test_claims(roles=["researcher"])
    result = engine.evaluate(claims, make_request(max_tokens=10000))
    assert result.allowed is False
    assert "max_tokens" in result.violations[0]


def test_a_request_without_max_tokens_gets_the_role_limit_in_the_result() -> None:
    request = make_request()
    result = engine.evaluate(make_test_claims(roles=["researcher"]), request)
    assert result.allowed is True
    assert result.max_tokens == 4096
    assert request.max_tokens is None  # the request itself is not changed


def test_a_request_within_the_role_limit_keeps_its_own_max_tokens() -> None:
    request = make_request(max_tokens=100)
    result = engine.evaluate(make_test_claims(roles=["researcher"]), request)
    assert result.max_tokens is None
    assert request.max_tokens == 100


def test_rejects_tools_not_in_role_allowlist() -> None:
    claims = make_test_claims(roles=["researcher"])
    request = make_request(tools=[{"type": "function", "function": {"name": "delete_files"}}])
    result = engine.evaluate(claims, request)
    assert result.allowed is False
    assert "Tool" in result.violations[0]


def test_allows_any_tool_for_roles_with_wildcard_tools() -> None:
    claims = make_test_claims(roles=["writer"])
    request = make_request(
        model="gpt-4o-mini",
        tools=[{"type": "function", "function": {"name": "anything"}}],
    )
    assert engine.evaluate(claims, request).allowed is True


def test_rejects_request_with_pii_email() -> None:
    claims = make_test_claims(roles=["researcher"])
    request = make_request(messages=[{"role": "user", "content": "Send to john@example.com"}])
    result = engine.evaluate(claims, request)
    assert result.allowed is False
    assert "PII" in result.violations[0]
    assert "email" in result.violations[0]


def test_rejects_request_with_pii_ssn() -> None:
    claims = make_test_claims(roles=["researcher"])
    request = make_request(messages=[{"role": "user", "content": "SSN is 123-45-6789"}])
    result = engine.evaluate(claims, request)
    assert result.allowed is False
    assert "PII" in result.violations[0]


def test_rejects_unknown_role() -> None:
    result = engine.evaluate(make_test_claims(roles=["hacker"]), make_request())
    assert result.allowed is False
    assert "No matching role" in result.violations[0]


def test_collects_multiple_violations() -> None:
    claims = make_test_claims(roles=["researcher"])
    request = make_request(
        model="gpt-4-turbo",
        max_tokens=50000,
        messages=[{"role": "user", "content": "Email john@test.com"}],
    )
    result = engine.evaluate(claims, request)
    assert result.allowed is False
    assert len(result.violations) >= 2


def test_first_known_role_in_the_claim_list_wins() -> None:
    claims = make_test_claims(roles=["unknown", "writer"])
    result = engine.evaluate(claims, make_request(model="gpt-4o-mini"))
    assert result.allowed is True


def test_policy_file_thresholds_match_the_shipped_policy() -> None:
    """These numbers are printed in the book; pin them."""
    policy = load_policy_file(FIXTURE_POLICY)
    assert policy.roles["researcher"].max_tokens == 4096
    assert policy.roles["researcher"].allowed_models == ["gpt-4o", "gpt-4o-mini"]
    assert policy.roles["writer"].tools == ["*"]
    assert policy.pii.action == "block"
    assert policy.eu_ai_act.log_retention_days == 365
    assert policy.rate_limit.window_ms == 60_000
    assert policy.rate_limit.max_requests == 60
