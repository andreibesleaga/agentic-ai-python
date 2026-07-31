"""Structured-output contracts for the eco-pharma pipeline (port of `src/schemas.ts`).

The teaching point of this example is *schema discipline at every boundary*: the
value is not in the three agents, it is in the fact that nothing crosses between
them untyped. The TypeScript original enforces that with zod; here it is
pydantic, handed straight to Gemini as a `response_schema` so the model is
constrained at generation time and validated again on the way back.

Field names stay camelCase on the wire (`currentMaterials`, `sustainabilityScore`)
so the JSON this pipeline prints is byte-comparable with the TypeScript version's
output; Python code reads the snake_case attribute names.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class _CamelModel(BaseModel):
    """Snake_case in Python, camelCase on the wire - one config, five schemas."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class VisionOutput(_CamelModel):
    """Agent 1's contract: what the packaging is made of, and what the drug needs."""

    current_materials: list[str] = Field(
        description="Materials visible in the packaging image",
    )
    chemical_constraints: list[str] = Field(
        description="Storage requirements from the text",
    )


class Proposal(_CamelModel):
    material: str
    reasoning: str
    # zod's `z.number().min(1).max(10)` is not integer-only, so neither is this.
    sustainability_score: float = Field(ge=1, le=10)


class EsgOutput(_CamelModel):
    """Agent 2's contract: substitute materials, each with a score and a reason."""

    proposed_alternatives: list[Proposal]


class RejectedProposal(_CamelModel):
    material: str
    rejection_reason: str


class ApprovedRedesign(_CamelModel):
    material: str
    justification: str


class FinalReport(_CamelModel):
    """Agents 3+4's contract: the auditable record of what was rejected and why."""

    original_state: VisionOutput
    rejected_proposals: list[RejectedProposal]
    approved_redesign: ApprovedRedesign
