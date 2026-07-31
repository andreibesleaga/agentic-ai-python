"""Port of `tests/unit/config.test.ts`, plus the env-parsing cases zod handled implicitly."""

from __future__ import annotations

import pytest
from config import Config, has_direct_tls_listener, load_config
from pydantic import ValidationError

BASE_ENV: dict[str, str | None] = {
    "UPSTREAM_API_KEY": "test-key",
    "JWT_SECRET": "test-secret",
}


def env(**overrides: str) -> dict[str, str | None]:
    values: dict[str, str | None] = dict(BASE_ENV)
    values.update(overrides)
    return values


def test_loads_defaults_for_optional_values() -> None:
    config = load_config(env())

    assert config.port == 8080
    assert config.upstream_url == "https://api.openai.com"
    assert config.agent_tls_terminated is False
    assert has_direct_tls_listener(config) is False


def test_enables_direct_tls_listener_when_key_and_cert_are_both_configured() -> None:
    config = load_config(env(TLS_KEY_FILE="./key.pem", TLS_CERT_FILE="./cert.pem"))

    assert config.tls_key_file == "./key.pem"
    assert config.tls_cert_file == "./cert.pem"
    assert has_direct_tls_listener(config) is True


def test_rejects_partial_tls_configuration() -> None:
    with pytest.raises(ValidationError) as excinfo:
        load_config(env(TLS_KEY_FILE="./key.pem"))

    assert "TLS_KEY_FILE and TLS_CERT_FILE must be set together" in str(excinfo.value)


def test_requires_upstream_api_key_and_jwt_secret() -> None:
    with pytest.raises(ValidationError):
        load_config({"JWT_SECRET": "test-secret"})


def test_treats_empty_values_as_unset() -> None:
    """`.env.example` ships every key with an empty value; that must mean "default"."""
    config = load_config(env(PORT="", UPSTREAM_URL="", POLICY_FILE=""))

    assert config.port == 8080
    assert config.upstream_url == "https://api.openai.com"
    assert config.policy_file == "./policies.yml"


def test_reads_attestation_flags_as_real_booleans() -> None:
    """`AGENT_TLS_TERMINATED=false` means false — the zod-coercion footgun is not ported."""
    assert load_config(env(AGENT_TLS_TERMINATED="false")).agent_tls_terminated is False
    assert load_config(env(AGENT_TLS_TERMINATED="true")).agent_tls_terminated is True
    assert load_config(env(AUDIT_LOG_ENCRYPTED_AT_REST="1")).audit_log_encrypted_at_rest is True


def test_parses_numeric_overrides_and_enforces_bounds() -> None:
    config = load_config(env(PORT="9000", CIRCUIT_BREAKER_THRESHOLD="3"))
    assert config.port == 9000
    assert config.circuit_breaker_threshold == 3

    with pytest.raises(ValidationError):
        load_config(env(CIRCUIT_BREAKER_WINDOW_MS="10"))  # floor is 1000 ms


def test_config_is_constructible_directly_for_tests() -> None:
    config = Config(upstream_api_key="k", jwt_secret="s")
    assert config.audit_log_file == "./audit.jsonl"
    assert config.rate_limit_max == 60
