#!/usr/bin/env python3
"""Mint a test agent JWT. Port of `scripts/generate-token.ts`.

    uv run python examples/ch15-governance/compliance-proxy/scripts/generate_token.py

Ephemeral identity in one file: the token carries the agent id, its roles and
its budget, and expires in an hour. The proxy trusts the signature, then asks
`policies.yml` what that role may actually do — the claims are an identity, not
a permission grant.
"""

from __future__ import annotations

import json
import os
import time

import jwt

DEFAULT_SECRET = "dev-secret-change-me-in-production"
TOKEN_LIFETIME_SECONDS = 3600
ALGORITHM = "HS256"


def build_payload(issued_at: int) -> dict[str, object]:
    """Claim names are camelCase because the TypeScript proxy reads the same token."""
    return {
        "sub": "agent-001",
        "roles": ["researcher"],
        "allowedModels": ["gpt-4o", "gpt-4o-mini"],
        "maxTokens": 4096,
        "dataBoundary": "eu",
        "iat": issued_at,
        "exp": issued_at + TOKEN_LIFETIME_SECONDS,
    }


def main() -> int:
    secret = os.environ.get("JWT_SECRET") or DEFAULT_SECRET
    payload = build_payload(int(time.time()))
    token = jwt.encode(payload, secret, algorithm=ALGORITHM)

    print("JWT Token (valid 1 hour):")
    print(token)
    print("\nPayload:")
    print(json.dumps(payload, indent=2))
    print(
        "\nUsage:\n"
        "curl -X POST http://localhost:8080/v1/chat/completions \\\n"
        f'  -H "Authorization: Bearer {token}" \\\n'
        '  -H "Content-Type: application/json" \\\n'
        '  -d \'{"model":"gpt-4o","messages":[{"role":"user","content":"Hello"}]}\''
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
