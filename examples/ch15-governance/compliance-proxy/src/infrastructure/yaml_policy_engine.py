"""Policy-as-code engine. Port of `src/infrastructure/yaml-policy-engine.ts`.

The rules live in `policies.yml`, not in this file: model allowlist, per-role
token ceiling, tool allowlist (`"*"` for any) and PII blocking. Editing the
YAML changes what every agent may do; it is read once at startup, so a change
needs a restart.

Unlike the TypeScript original the constructor takes an already-parsed
`PolicyFile` and `load_policy_file` does the reading — the class stays pure and
the file I/O sits at the edge where it belongs. (TypeScript has it the other
way round, with an `Object.create` trick for the pure path.)
"""

from __future__ import annotations

from pathlib import Path

import yaml
from domain.types import (
    ChatCompletionRequest,
    JwtClaims,
    PolicyFile,
    PolicyResult,
    PolicyRole,
)

from infrastructure.pii_detector import PiiDetector

WILDCARD_TOOL = "*"


def load_policy_file(policy_file_path: str | Path) -> PolicyFile:
    """Read and validate `policies.yml`. The only I/O in this module."""
    raw = Path(policy_file_path).read_text(encoding="utf-8")
    return PolicyFile.model_validate(yaml.safe_load(raw))


class YamlPolicyEngine:
    def __init__(self, policy: PolicyFile) -> None:
        self.policy = policy
        self.pii_detector = PiiDetector(policy.pii.patterns)

    def evaluate(self, claims: JwtClaims, request: ChatCompletionRequest) -> PolicyResult:
        role = self._resolve_role(claims.roles)
        if role is None:
            joined = ", ".join(claims.roles)
            return PolicyResult(
                allowed=False,
                violations=[f"No matching role found for roles: [{joined}]"],
            )

        violations: list[str] = []
        self._check_model(violations, role, request)
        self._check_max_tokens(violations, role, request)
        self._check_tools(violations, role, request)
        self._check_pii(violations, request)
        default_cap = role.max_tokens if request.max_tokens is None else None
        return PolicyResult(
            allowed=len(violations) == 0, violations=violations, max_tokens=default_cap
        )

    def _resolve_role(self, roles: list[str]) -> PolicyRole | None:
        """First claimed role that the policy file knows about wins."""
        for role_name in roles:
            role = self.policy.roles.get(role_name)
            if role is not None:
                return role
        return None

    def _check_model(
        self,
        violations: list[str],
        role: PolicyRole,
        request: ChatCompletionRequest,
    ) -> None:
        if request.model not in role.allowed_models:
            allowed = ", ".join(role.allowed_models)
            violations.append(
                f'Model "{request.model}" not allowed for role. Allowed: [{allowed}]'
            )

    def _check_max_tokens(
        self,
        violations: list[str],
        role: PolicyRole,
        request: ChatCompletionRequest,
    ) -> None:
        # No cap asked for is not a violation: `evaluate` returns the role's cap to add.
        if request.max_tokens is not None and request.max_tokens > role.max_tokens:
            violations.append(
                f"max_tokens {request.max_tokens} exceeds role limit of {role.max_tokens}"
            )

    def _check_tools(
        self,
        violations: list[str],
        role: PolicyRole,
        request: ChatCompletionRequest,
    ) -> None:
        if not request.tools or WILDCARD_TOOL in role.tools:
            return
        for tool in request.tools:
            if tool.function.name not in role.tools:
                violations.append(f'Tool "{tool.function.name}" not allowed for role')

    def _check_pii(self, violations: list[str], request: ChatCompletionRequest) -> None:
        if self.policy.pii.action != "block":
            return
        all_content = " ".join(message.content or "" for message in request.messages)
        matches = self.pii_detector.detect(all_content)
        if not matches:
            return
        types = list(dict.fromkeys(match.type for match in matches))
        violations.append(f"PII detected: [{', '.join(types)}]")
