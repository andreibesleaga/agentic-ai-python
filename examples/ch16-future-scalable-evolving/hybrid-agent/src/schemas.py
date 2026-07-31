"""Ch16 §16.7.4 — the typed plan structure the LLM must produce.

`Step` and `Plan` are the pydantic translation of the manuscript's Zod
schemas, field for field. The orchestrator runs every LLM response through
:func:`safe_parse_plan` so a malformed proposal can never reach the sandbox or
the MCP server — it is rejected at the boundary and the loop simply iterates.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError


class Step(BaseModel):
    """One plan step: either a typed MCP tool call or a sandboxed command."""

    kind: Literal["tool", "exec"]
    tool: str | None = None
    args: dict[str, Any] | None = None
    command: str | None = None


class Plan(BaseModel):
    """A non-empty ordered list of steps."""

    steps: list[Step] = Field(min_length=1)


def safe_parse_plan(candidate: object) -> Plan | None:
    """The Zod `safeParse` boundary, as a value-returning function.

    Returns the parsed :class:`Plan`, or ``None`` when the candidate does not
    match — never raises, because "the model produced garbage" is an expected
    outcome of the loop, not an error condition.
    """
    try:
        return Plan.model_validate(candidate)
    except ValidationError:
        return None
