"""Pipeline tests - a translation of the TypeScript `tests/pipeline.test.ts`.

The TS suite mocks the `ai` module so `generateObject` returns dummy data chosen
by the schema it was handed. Here the same idea is expressed by injecting a
`StubLlm` through the seam - no module patching needed, because every agent
takes its `llm` as a parameter.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import TypeVar

import pytest
from llm import CannedLlm, canned
from pipeline import run_auditor_agent, run_esg_agent, run_vision_agent
from pydantic import BaseModel, ValidationError
from schemas import EsgOutput, FinalReport, VisionOutput

T = TypeVar("T", bound=BaseModel)

EXAMPLE = Path(__file__).resolve().parent.parent

# The exact dummy payloads the TypeScript mock returns.
TS_MOCK = {
    "EsgOutput": {
        "proposedAlternatives": [
            {"material": "Molded Pulp", "reasoning": "Eco", "sustainabilityScore": 9}
        ]
    },
    "FinalReport": {
        "originalState": {"currentMaterials": [], "chemicalConstraints": []},
        "rejectedProposals": [
            {"material": "Molded Pulp", "rejectionReason": "No moisture barrier"}
        ],
        "approvedRedesign": {"material": "Alu-Alu", "justification": "Maintains barrier"},
    },
    "VisionOutput": {
        "currentMaterials": ["PVC", "Foil"],
        "chemicalConstraints": ["Moisture Barrier"],
    },
}


class StubLlm:
    """Stands in for the TS `mock.module('ai', ...)`: canned answers per schema,
    plus a record of every prompt so tests can assert what the agent asked."""

    live = False

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, bytes | None]] = []

    def generate_object(self, schema: type[T], prompt: str, image: bytes | None = None) -> T:
        self.calls.append((schema.__name__, prompt, image))
        return schema.model_validate(TS_MOCK[schema.__name__])


MOCK_CONTEXT = VisionOutput(
    current_materials=["PVC", "Foil"], chemical_constraints=["Moisture Barrier"]
)


# --- ported from tests/pipeline.test.ts -------------------------------------


def test_esg_agent_generates_proposals_based_on_context() -> None:
    result = run_esg_agent(StubLlm(), MOCK_CONTEXT)
    assert result.proposed_alternatives
    assert len(result.proposed_alternatives) > 0


def test_auditor_agent_successfully_rejects_invalid_materials() -> None:
    proposals = EsgOutput.model_validate(TS_MOCK["EsgOutput"])
    report = run_auditor_agent(StubLlm(), MOCK_CONTEXT, proposals)

    assert report.rejected_proposals
    assert report.approved_redesign
    assert report.approved_redesign.material == "Alu-Alu"  # matches the mock


# --- prompt / wiring fidelity ----------------------------------------------


def test_vision_agent_sends_the_image_and_the_specs_in_one_call() -> None:
    """The Chapter 1 point: multimodal context extraction is ONE request, image
    part and text part together - not an upload followed by a question."""
    llm = StubLlm()
    context = run_vision_agent(llm, b"\x89PNG-pretend", "Keep below 25C.")

    assert len(llm.calls) == 1
    schema_name, prompt, image = llm.calls[0]
    assert schema_name == "VisionOutput"
    assert image == b"\x89PNG-pretend"
    assert "Extract the materials from this packaging image" in prompt
    assert "Keep below 25C." in prompt
    assert context.current_materials == ["PVC", "Foil"]


def test_esg_agent_prompt_carries_the_vision_agent_materials() -> None:
    llm = StubLlm()
    run_esg_agent(llm, MOCK_CONTEXT)
    _, prompt, image = llm.calls[0]
    assert "PVC, Foil" in prompt
    assert "Propose 3 highly sustainable alternative packaging materials." in prompt
    assert image is None  # text-only stage


def test_auditor_prompt_carries_the_constraints_and_the_serialized_proposals() -> None:
    llm = StubLlm()
    proposals = EsgOutput.model_validate(TS_MOCK["EsgOutput"])
    run_auditor_agent(llm, MOCK_CONTEXT, proposals)
    _, prompt, _ = llm.calls[0]
    assert "You are an FDA Auditor." in prompt
    assert "Drug Constraints: Moisture Barrier." in prompt
    # Proposals are handed over as JSON, camelCase, exactly like the TS version.
    assert '"sustainabilityScore": 9.0' in prompt or '"sustainabilityScore":9.0' in prompt
    assert "Molded Pulp" in prompt


# --- schema boundary --------------------------------------------------------


def test_sustainability_score_is_range_checked() -> None:
    with pytest.raises(ValidationError):
        EsgOutput.model_validate(
            {
                "proposedAlternatives": [
                    {"material": "X", "reasoning": "y", "sustainabilityScore": 42}
                ]
            }
        )


def test_report_serializes_back_to_the_typescript_camelcase_shape() -> None:
    dumped = canned(FinalReport).model_dump(by_alias=True)
    assert set(dumped) == {"originalState", "rejectedProposals", "approvedRedesign"}
    assert set(dumped["originalState"]) == {"currentMaterials", "chemicalConstraints"}
    assert set(dumped["approvedRedesign"]) == {"material", "justification"}


# --- end to end -------------------------------------------------------------


def test_full_offline_pipeline_rejects_pulp_and_approves_alu_alu() -> None:
    """The whole chain on the shipped fixture: image -> materials -> proposals ->
    audited report, with the moisture-sensitive drug knocking out the fibre
    options."""
    llm = CannedLlm()
    image = (EXAMPLE / "fixtures" / "blister_pack.png").read_bytes()

    context = run_vision_agent(llm, image, "Highly sensitive to moisture.")
    proposals = run_esg_agent(llm, context)
    report = run_auditor_agent(llm, context, proposals)

    assert "PVC blister film" in context.current_materials
    assert len(proposals.proposed_alternatives) == 3
    rejected = {r.material for r in report.rejected_proposals}
    assert "Molded Pulp" in rejected
    assert report.approved_redesign.material not in rejected
    assert report.original_state == context


def test_main_runs_offline_and_exits_zero() -> None:
    """Runs the real entry point in a subprocess with no keys in the env."""
    result = subprocess.run(
        [sys.executable, str(EXAMPLE / "src" / "main.py")],
        capture_output=True,
        text=True,
        env={"PATH": "", "HOME": str(EXAMPLE)},
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "offline (canned fixture)" in result.stdout
    assert "FINAL APPROVED REPORT:" in result.stdout
    payload = json.loads(result.stdout.split("FINAL APPROVED REPORT:", 1)[1])
    assert payload["approvedRedesign"]["material"]
