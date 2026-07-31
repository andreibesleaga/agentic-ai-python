"""JWT helpers. Port of `tests/fixtures/jwt-keys.ts`.

The TypeScript fixture stamps `iat`/`exp` from the wall clock; these are fixed
constants instead, so no test result can depend on when it was run. `EXPIRES_AT`
is far in the future because a token has to *verify* — the expired-token case
uses its own fixed pair of timestamps.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import jwt
from domain.types import JwtClaims

TEST_JWT_SECRET = "test-secret-for-compliance-proxy-unit-tests"
FIXTURE_POLICY = str(Path(__file__).resolve().parent / "policies.yml")

ISSUED_AT = 1_767_225_600  # 2026-01-01T00:00:00Z
EXPIRES_AT = 4_102_444_800  # 2100-01-01T00:00:00Z


def make_test_claims(**overrides: Any) -> JwtClaims:
    payload: dict[str, Any] = {
        "sub": "agent-001",
        "roles": ["researcher"],
        "allowedModels": ["gpt-4o", "gpt-4o-mini"],
        "maxTokens": 4096,
        "iat": ISSUED_AT,
        "exp": EXPIRES_AT,
    }
    payload.update(overrides)
    return JwtClaims.model_validate(payload)


def sign_jwt(claims: JwtClaims, secret: str = TEST_JWT_SECRET) -> str:
    payload = claims.model_dump(by_alias=True, exclude_none=True)
    return jwt.encode(payload, secret, algorithm="HS256")
