"""Startup encryption-posture check. Port of `src/infrastructure/encryption-policy-validator.ts`.

Some controls cannot be enforced by code inside the proxy — whether the audit
disk is encrypted, or whether ingress really is HTTPS — so the policy demands
an *attestation* instead, and the operator signs it with an environment
variable. `action: block` turns a missing attestation into a refusal to start;
`action: notify` turns it into a warning. Pure function: it reads the config it
is handed and returns findings, performing no I/O of its own.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import urlparse

from config import Config, has_direct_tls_listener
from domain.types import InTransitEncryptionPolicy, PolicyFile

LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})

AGENT_TLS_MESSAGE = (
    "Encryption in transit attestation missing: set AGENT_TLS_TERMINATED=true when the proxy "
    "is deployed behind HTTPS or mTLS, or configure TLS_KEY_FILE and TLS_CERT_FILE for a "
    "native HTTPS listener."
)
AT_REST_MESSAGE = (
    "Encryption at rest attestation missing: set AUDIT_LOG_ENCRYPTED_AT_REST=true when audit "
    "logs are stored on encrypted disks or managed encrypted storage."
)


@dataclass
class EncryptionPostureAssessment:
    """Findings from the check: `errors` stop startup, `warnings` are printed."""

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add(self, action: Literal["block", "notify"], message: str) -> None:
        if action == "block":
            self.errors.append(message)
            return
        self.warnings.append(message)


def assess_encryption_posture(config: Config, policy: PolicyFile) -> EncryptionPostureAssessment:
    assessment = EncryptionPostureAssessment()
    encryption = policy.encryption
    if encryption is None:
        return assessment

    _check_upstream_transport(assessment, config, encryption.in_transit)
    _check_agent_transport(assessment, config, encryption.in_transit)

    at_rest = encryption.at_rest
    if at_rest.require_encrypted_audit_logs and not config.audit_log_encrypted_at_rest:
        assessment.add(at_rest.action, AT_REST_MESSAGE)

    return assessment


def _check_upstream_transport(
    assessment: EncryptionPostureAssessment,
    config: Config,
    in_transit: InTransitEncryptionPolicy,
) -> None:
    if not in_transit.require_tls_upstream:
        return

    upstream = urlparse(config.upstream_url)
    if upstream.scheme == "https":
        return

    if upstream.hostname in LOOPBACK_HOSTS and in_transit.allow_insecure_loopback:
        assessment.warnings.append(
            f"Encryption in transit warning: upstream {config.upstream_url} uses plaintext "
            "loopback transport under an explicit local-development exception."
        )
        return

    assessment.add(
        in_transit.action,
        f"Encryption in transit violation: upstream {config.upstream_url} must use HTTPS.",
    )


def _check_agent_transport(
    assessment: EncryptionPostureAssessment,
    config: Config,
    in_transit: InTransitEncryptionPolicy,
) -> None:
    if not in_transit.require_tls_for_agent_connections:
        return
    if config.agent_tls_terminated or has_direct_tls_listener(config):
        return
    assessment.add(in_transit.action, AGENT_TLS_MESSAGE)
