"""Ch14 §14.9 — the typed run result.

Port of the TypeScript `src/result.ts`: zod's `ResultSchema` becomes a pydantic
model. Same five fields, same optionality, same non-negative-integer
constraints. Every exit path out of the agent — success, guardrail trip,
verifier rejection — funnels through this one shape, which is what makes the
loop's failure modes *data* instead of exceptions.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class Result(BaseModel):
    """`{ok: true, output, ...}` or `{ok: false, reason, ...}` — never a raise."""

    ok: bool
    output: str | None = None
    reason: str | None = None
    iterations: int = Field(ge=0)
    # TypeScript `totalTokens`, snake_cased for Python.
    total_tokens: int = Field(ge=0)
