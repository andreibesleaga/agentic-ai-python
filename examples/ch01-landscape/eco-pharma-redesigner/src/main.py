"""ch01 eco-pharma-redesigner entry point (port of `src/index.ts`).

Run the whole pipeline:
    uv run python examples/ch01-landscape/eco-pharma-redesigner/src/main.py

With no `GOOGLE_API_KEY` / `GEMINI_API_KEY` set, all three agents replay
`fixtures/analysis.json` and the run always exits 0. Set a key and the identical
code calls Gemini for real - including the inline base64 image part.
"""

from __future__ import annotations

import json
from pathlib import Path

from llm import make_llm, model_name
from pipeline import run_auditor_agent, run_esg_agent, run_vision_agent

# The packaging photo the vision agent looks at. The TypeScript original inlines
# a 1x1 base64 pixel; here a small real PNG is checked in so the live path
# actually has something to describe.
IMAGE_PATH = Path(__file__).resolve().parent.parent / "fixtures" / "blister_pack.png"

DRUG_SPECS = (
    "Amoxicillin 500mg. Highly sensitive to moisture. "
    "Must have absolute moisture barrier. Keep below 25C."
)


def _load_env() -> None:
    """Mirrors the TypeScript `import 'dotenv/config'`: read this example's own
    .env if one exists. Absent file or absent package -> silent no-op, because
    the offline path needs neither."""
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - python-dotenv is a root dependency
        return
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def main() -> int:
    _load_env()
    print("Starting Eco-Pharma Auditor Pipeline...\n")

    llm = make_llm()
    mode = f"live ({model_name()})" if llm.live else "offline (canned fixture)"
    print(f"   mode: {mode}\n")

    image = IMAGE_PATH.read_bytes()

    print("Agent 1: Analyzing Image & Specs...")
    context = run_vision_agent(llm, image, DRUG_SPECS)
    print(f"   -> Found: {', '.join(context.current_materials)}")

    print("Agent 2: Generating Green Proposals...")
    proposals = run_esg_agent(llm, context)
    print(f"   -> Proposed: {', '.join(p.material for p in proposals.proposed_alternatives)}")

    print("Agent 3 & 4: FDA Audit & Final Synthesis...")
    report = run_auditor_agent(llm, context, proposals)

    print("\nFINAL APPROVED REPORT:")
    print(json.dumps(report.model_dump(by_alias=True), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
