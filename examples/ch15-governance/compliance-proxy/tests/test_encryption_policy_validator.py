"""Port of `tests/unit/encryption-policy-validator.test.ts`."""

from __future__ import annotations

from typing import Any

from domain.types import PolicyFile
from fakes import make_config
from infrastructure.encryption_policy_validator import assess_encryption_posture


def make_policy(
    in_transit: dict[str, Any] | None = None,
    at_rest: dict[str, Any] | None = None,
) -> PolicyFile:
    return PolicyFile.model_validate(
        {
            "version": "1.0",
            "roles": {},
            "pii": {"action": "block", "patterns": []},
            "content_safety": {
                "prompt_injection": True,
                "blocked_command_patterns": [],
                "blocked_attack_patterns": [],
            },
            "eu_ai_act": {"transparency_headers": True, "log_retention_days": 365},
            "encryption": {
                "in_transit": {
                    "action": "block",
                    "require_tls_upstream": True,
                    "require_tls_for_agent_connections": False,
                    "allow_insecure_loopback": True,
                    **(in_transit or {}),
                },
                "at_rest": {
                    "action": "notify",
                    "require_encrypted_audit_logs": True,
                    **(at_rest or {}),
                },
            },
            "rate_limit": {"window_ms": 60_000, "max_requests": 60},
        }
    )


REQUIRE_AGENT_TLS = {
    "action": "block",
    "require_tls_for_agent_connections": True,
    "require_tls_upstream": True,
    "allow_insecure_loopback": True,
}


def test_blocks_non_https_upstreams_when_no_loopback_exception_applies() -> None:
    assessment = assess_encryption_posture(
        make_config(upstream_url="http://example.com"),
        make_policy(),
    )
    assert "must use HTTPS" in assessment.errors[0]


def test_warns_instead_of_blocking_for_plaintext_loopback_upstream_exceptions() -> None:
    assessment = assess_encryption_posture(
        make_config(upstream_url="http://localhost:11434"),
        make_policy(),
    )
    assert assessment.errors == []
    assert "plaintext loopback transport" in assessment.warnings[0]


def test_warns_when_audit_log_encryption_at_rest_is_not_attested() -> None:
    assessment = assess_encryption_posture(make_config(), make_policy())
    assert any("AUDIT_LOG_ENCRYPTED_AT_REST" in warning for warning in assessment.warnings)


def test_blocks_when_agent_transport_tls_is_required_but_not_attested() -> None:
    assessment = assess_encryption_posture(
        make_config(),
        make_policy(in_transit=REQUIRE_AGENT_TLS),
    )
    assert "AGENT_TLS_TERMINATED" in assessment.errors[0]


def test_passes_cleanly_when_all_encryption_attestations_are_satisfied() -> None:
    assessment = assess_encryption_posture(
        make_config(agent_tls_terminated=True, audit_log_encrypted_at_rest=True),
        make_policy(in_transit=REQUIRE_AGENT_TLS),
    )
    assert assessment.errors == []
    assert assessment.warnings == []


def test_passes_agent_transport_encryption_when_a_native_https_listener_is_configured() -> None:
    assessment = assess_encryption_posture(
        make_config(tls_key_file="./dev-key.pem", tls_cert_file="./dev-cert.pem"),
        make_policy(in_transit=REQUIRE_AGENT_TLS),
    )
    assert assessment.errors == []


def test_returns_no_findings_when_the_policy_has_no_encryption_section() -> None:
    policy = make_policy()
    policy.encryption = None
    assessment = assess_encryption_posture(make_config(upstream_url="http://example.com"), policy)
    assert assessment.errors == []
    assert assessment.warnings == []


def test_notify_action_downgrades_an_upstream_violation_to_a_warning() -> None:
    assessment = assess_encryption_posture(
        make_config(upstream_url="http://example.com"),
        make_policy(in_transit={"action": "notify", "allow_insecure_loopback": False}),
    )
    assert assessment.errors == []
    assert "must use HTTPS" in assessment.warnings[0]
