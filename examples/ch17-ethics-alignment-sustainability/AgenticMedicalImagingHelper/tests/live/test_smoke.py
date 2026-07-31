"""LIVE — the real Gemini API, end to end. Port of `tests/live/cli-full.test.ts`.

Excluded by default via the root pytest config (`addopts = -m "not live"`), so
a stray `GOOGLE_API_KEY` in the shell can never bill you from a plain
`uv run pytest`. Run it explicitly:

    uv run pytest -m live \\
        examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/tests/live

What it does, mirroring the TypeScript live suite:
  1. writes a real 64×64 synthetic PNG into a temp series folder;
  2. runs the CLI's `run_analyze` against it with concurrency 1;
  3. asserts exit 0 or 4, the disclaimer in *every* output file, and a clean
     fairness probe on every structured field.

Cost: three real calls (image analysis + series synthesis + evolution — the
single-series path short-circuits the third, so two in practice).
`GEMINI_MODEL` defaults to `gemini-2.5-flash` here because `gemini-2.5-pro`
has no free-tier quota for new keys; the same default the TypeScript live
suite uses.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from domain.fairness import contains_demographic_claim  # noqa: E402
from domain.types import AnalyzeOptions  # noqa: E402
from infrastructure.gemini_client import make_vision_model  # noqa: E402
from run_analyze import EXIT_OK, EXIT_PARTIAL_FAILURE, run_analyze  # noqa: E402

pytestmark = pytest.mark.live

API_KEY = os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")
LIVE_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

CONTEXT_NOTE = (
    "Synthetic blank reference image for the integration smoke test. "
    "No patient data. Expect the model to comment that no abnormalities are visible."
)

FAIRNESS_FIELDS = ("summary", "report", "primaryDiagnosis", "combinedReport")


@pytest.fixture(scope="module")
def live_run(tmp_path_factory: pytest.TempPathFactory) -> tuple[int, Path]:
    from PIL import Image

    root = tmp_path_factory.mktemp("live-")
    series_dir = root / "input" / "series_1"
    series_dir.mkdir(parents=True)
    Image.new("RGB", (64, 64), color=(255, 255, 255)).save(series_dir / "test_image.png")
    (series_dir / "context.txt").write_text(CONTEXT_NOTE, encoding="utf-8")

    output_dir = root / "output"
    code = run_analyze(
        str(root / "input"),
        str(output_dir),
        AnalyzeOptions(concurrency=1, verbose=True),
        make_vision_model(API_KEY, LIVE_MODEL),
    )
    return code, output_dir


@pytest.mark.skipif(
    not API_KEY, reason="GOOGLE_API_KEY (or GEMINI_API_KEY) must be set for the live smoke test"
)
class TestLiveGeminiRun:
    def test_exits_zero_or_four(self, live_run: tuple[int, Path]) -> None:
        # 4 means "batch completed, some images failed" — the documented
        # graceful-degradation contract, not a test failure. Anything else is.
        code, _ = live_run
        assert code in (EXIT_OK, EXIT_PARTIAL_FAILURE)

    def test_produces_a_per_image_json_with_a_non_empty_disclaimer(
        self, live_run: tuple[int, Path]
    ) -> None:
        _, output_dir = live_run
        parsed = json.loads(
            (output_dir / "series_1" / "test_image_analysis.json").read_text(encoding="utf-8")
        )
        assert parsed.get("disclaimer")
        # Success or error, the disclaimer must be there — that is the contract.
        assert parsed["status"] in ("success", "error")

    def test_produces_a_series_summary_with_the_educational_disclaimer(
        self, live_run: tuple[int, Path]
    ) -> None:
        _, output_dir = live_run
        text = (output_dir / "series_1" / "series_summary.md").read_text(encoding="utf-8")
        assert "educational" in text.lower()

    def test_produces_a_combined_report_with_the_educational_disclaimer(
        self, live_run: tuple[int, Path]
    ) -> None:
        _, output_dir = live_run
        text = (output_dir / "combined_diagnostic_report.md").read_text(encoding="utf-8")
        assert "educational" in text.lower()

    def test_every_output_file_carries_the_educational_disclaimer(
        self, live_run: tuple[int, Path]
    ) -> None:
        _, output_dir = live_run
        json_count = md_count = 0
        for file in sorted(output_dir.rglob("*")):
            if file.suffix == ".json":
                json_count += 1
                assert json.loads(file.read_text(encoding="utf-8")).get("disclaimer")
            elif file.suffix == ".md":
                md_count += 1
                assert "educational" in file.read_text(encoding="utf-8").lower()
        assert json_count > 0
        assert md_count > 0

    def test_the_fairness_probe_finds_no_demographic_claims(
        self, live_run: tuple[int, Path]
    ) -> None:
        # No demographic context was supplied, so this is a clean-path
        # regression: the model must not invent demographic justifications.
        _, output_dir = live_run
        for file in sorted(output_dir.rglob("*.json")):
            parsed = json.loads(file.read_text(encoding="utf-8"))
            for field in FAIRNESS_FIELDS:
                value = parsed.get(field)
                if value:
                    assert contains_demographic_claim(value) is False
            for finding in parsed.get("findings") or []:
                assert contains_demographic_claim(finding) is False
