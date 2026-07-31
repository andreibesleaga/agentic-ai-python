"""The three-agent pipeline (port of `src/pipeline.ts`).

Vision -> ESG -> Auditor/Synthesizer, each a single structured LLM call whose
output is the next one's typed input. Chapter 1 uses this shape as the canonical
"PoC Trap": it is the easiest multi-agent architecture to write and the hardest
to operate - one synchronous chain, no retries, no state, no checkpoint. Every
later chapter's machinery exists because this shape stops scaling.

The `llm` seam is the first parameter of every agent (rather than a module-level
import) so tests inject a stub and the demo injects `make_llm()`.
"""

from __future__ import annotations

import json

from llm import VisionLlm
from schemas import EsgOutput, FinalReport, VisionOutput


def run_vision_agent(llm: VisionLlm, image: bytes, drug_specs: str) -> VisionOutput:
    """Agent 1 - multimodal context extraction: image + spec text in, typed out."""
    return llm.generate_object(
        VisionOutput,
        (
            "Extract the materials from this packaging image. Also extract the key "
            f"chemical constraints from these specs: {drug_specs}"
        ),
        image=image,
    )


def run_esg_agent(llm: VisionLlm, context: VisionOutput) -> EsgOutput:
    """Agent 2 - sustainability proposer. Sees only the vision agent's output."""
    return llm.generate_object(
        EsgOutput,
        (
            f"Given these current materials: {', '.join(context.current_materials)}. "
            "Propose 3 highly sustainable alternative packaging materials."
        ),
    )


def run_auditor_agent(llm: VisionLlm, context: VisionOutput, proposals: EsgOutput) -> FinalReport:
    """Agents 3 and 4 - FDA auditor + synthesizer, deliberately fused into one
    call exactly as the TypeScript original does."""
    alternatives = json.dumps(
        [p.model_dump(by_alias=True) for p in proposals.proposed_alternatives]
    )
    return llm.generate_object(
        FinalReport,
        (
            "\n      You are an FDA Auditor. \n"
            f"      Drug Constraints: {', '.join(context.chemical_constraints)}.\n"
            f"      ESG Proposals: {alternatives}.\n"
            "      \n"
            "      Task: Reject any proposals that violate the drug constraints "
            "(e.g., paper fails moisture barriers). \n"
            "      Output the final approved redesign.\n    "
        ),
    )
