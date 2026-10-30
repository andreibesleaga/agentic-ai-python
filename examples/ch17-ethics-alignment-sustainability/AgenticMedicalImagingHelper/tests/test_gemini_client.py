"""Port of `tests/unit/infrastructure/gemini-client.test.ts`.

The TypeScript suite mocks `model.generateContent`; here the same seam is
:class:`ScriptedVisionModel`, injected through the constructor rather than
monkeypatched. The image fixture is a real PNG written by Pillow, so the
preprocessing path runs for real.
"""

from __future__ import annotations

import io
import re
import threading
from pathlib import Path

import pytest
from domain.types import DISCLAIMER, MAX_CONTEXT_LENGTH, ImageAnalysis, SeriesSummary
from fakes import (
    FIXED_NOW,
    RaisingVisionModel,
    ScriptedVisionModel,
    fixed_clock,
    make_series_summary,
    write_png,
)
from infrastructure.gemini_client import (
    GeminiAnalysisClient,
    ImagePart,
    prepare_image_for_gemini,
    utc_now_iso,
    with_timeout,
)

SAMPLE_IMAGE_ANALYSIS_RESPONSE = """
### 1. Image Type & Region
- Modality: X-ray
- Region: Chest (AP)
- Quality: Good

### 2. Key Findings
- Clear lung fields
- Normal cardiac silhouette

### 3. Diagnostic Assessment
- Primary: Normal chest X-ray (confidence: 90%)
- Differential: None significant

### 4. Patient-Friendly Explanation
Your chest X-ray looks normal overall.

### 5. Research Context
[Search results: standard chest X-ray interpretation]
"""

SAMPLE_SERIES_RESPONSE = """
## Series Synthesis
- Primary Diagnosis: Normal
- Consistent Findings: Clear lung fields, normal cardiac silhouette
- Confidence: High
"""

SAMPLE_EVOLUTION_RESPONSE = """
## Temporal Evolution
- Progression: Stable
- Trends: No significant change
- Forecast: Condition expected to remain stable
- Recommendations: Routine follow-up
"""


@pytest.fixture(scope="module")
def fixture_image(tmp_path_factory: pytest.TempPathFactory) -> str:
    """A real 10×10 PNG — no Pillow mock needed, exactly as the TypeScript
    suite uses a real fixture rather than a `sharp` mock."""
    return str(write_png(tmp_path_factory.mktemp("images") / "test_image.png", size=(10, 10)))


def make_client(response: str) -> tuple[GeminiAnalysisClient, ScriptedVisionModel]:
    model = ScriptedVisionModel(response)
    return GeminiAnalysisClient(model, now=fixed_clock), model


BASE_ANALYSIS = ImageAnalysis(
    image_path="/fake/img.png",
    series_id="series_1",
    status="success",
    processed_at=FIXED_NOW,
    raw_response="Analysis 1",
)

BASE_SUMMARY: SeriesSummary = make_series_summary(
    "series_1",
    image_count=2,
    success_count=2,
    consistent_findings=[],
    report="Summary",
)


# ─── analyze_image ────────────────────────────────────────────────────────────


class TestAnalyzeImage:
    def test_returns_a_successful_analysis_on_valid_response(self, fixture_image: str) -> None:
        client, _ = make_client(SAMPLE_IMAGE_ANALYSIS_RESPONSE)

        result = client.analyze_image(fixture_image, "series_1")

        assert result.status == "success"
        assert result.series_id == "series_1"
        assert result.image_path == fixture_image
        assert result.raw_response is not None and "Chest" in result.raw_response
        assert result.disclaimer == DISCLAIMER
        assert result.processed_at

    def test_calls_generate_with_an_inline_image_part(self, fixture_image: str) -> None:
        client, model = make_client(SAMPLE_IMAGE_ANALYSIS_RESPONSE)

        client.analyze_image(fixture_image, "series_1")

        assert model.call_count == 1
        _prompt, image = model.calls[0]
        assert isinstance(image, ImagePart)
        assert image.mime_type == "image/png"
        assert image.data.startswith(b"\x89PNG")

    def test_returns_status_error_on_failure_without_raising(self, tmp_path: Path) -> None:
        client = GeminiAnalysisClient(ScriptedVisionModel("unused"), now=fixed_clock)

        result = client.analyze_image(str(tmp_path / "missing.png"), "series_1")

        assert result.status == "error"
        assert result.error_message
        assert result.disclaimer == DISCLAIMER

    def test_returns_status_error_when_the_model_raises(self, fixture_image: str) -> None:
        client = GeminiAnalysisClient(RaisingVisionModel("API timeout"), now=fixed_clock)

        result = client.analyze_image(fixture_image, "series_1")

        assert result.status == "error"
        assert result.error_message is not None and "API timeout" in result.error_message
        assert result.disclaimer == DISCLAIMER

    def test_no_modality_and_no_findings_when_response_has_no_patterns(
        self, fixture_image: str
    ) -> None:
        client, _ = make_client("Plain unstructured response with no medical patterns.")

        result = client.analyze_image(fixture_image, "series_1")

        assert result.status == "success"
        assert result.modality is None
        assert result.findings == []
        assert result.summary is None

    def test_extracts_modality_findings_and_summary(self, fixture_image: str) -> None:
        client, _ = make_client(SAMPLE_IMAGE_ANALYSIS_RESPONSE)

        result = client.analyze_image(fixture_image, "series_1")

        assert result.modality == "X-ray"
        assert result.findings == ["Clear lung fields", "Normal cardiac silhouette"]
        assert result.summary == "Your chest X-ray looks normal overall."


# ─── synthesize_series ────────────────────────────────────────────────────────


class TestSynthesizeSeries:
    def test_returns_a_summary_with_report_content(self) -> None:
        client, _ = make_client(SAMPLE_SERIES_RESPONSE)

        result = client.synthesize_series("series_1", [BASE_ANALYSIS], None)

        assert result.series_id == "series_1"
        assert "Series Synthesis" in result.report
        assert result.disclaimer == DISCLAIMER
        assert result.text_context_used is False

    def test_injects_text_context_wrapped_in_context_tags(self) -> None:
        client, model = make_client(SAMPLE_SERIES_RESPONSE)

        client.synthesize_series("series_1", [BASE_ANALYSIS], "Patient has COPD")

        assert model.call_count == 1
        prompt = model.last_prompt
        assert "<context>" in prompt
        assert "Patient has COPD" in prompt
        assert "</context>" in prompt

    def test_truncates_context_to_max_context_length(self) -> None:
        client, model = make_client(SAMPLE_SERIES_RESPONSE)

        client.synthesize_series("series_1", [BASE_ANALYSIS], "X" * 5000)

        match = re.search(r"<context>(.*?)</context>", model.last_prompt, re.DOTALL)
        assert match is not None
        assert len(match.group(1).strip()) <= MAX_CONTEXT_LENGTH

    def test_marks_text_context_used_true_when_context_is_provided(self) -> None:
        client, _ = make_client(SAMPLE_SERIES_RESPONSE)

        result = client.synthesize_series("series_1", [BASE_ANALYSIS], "Some notes")

        assert result.text_context_used is True

    def test_handles_analyses_where_raw_response_is_missing(self) -> None:
        client, _ = make_client(SAMPLE_SERIES_RESPONSE)
        analysis_without_raw = ImageAnalysis(
            image_path="/tmp/img.png", series_id="s1", status="success", processed_at=FIXED_NOW
        )

        result = client.synthesize_series("s1", [analysis_without_raw], None)

        assert result.series_id == "s1"

    def test_counts_successes_and_failures(self) -> None:
        client, _ = make_client(SAMPLE_SERIES_RESPONSE)
        failed = ImageAnalysis(
            image_path="/tmp/bad.png",
            series_id="series_1",
            status="error",
            processed_at=FIXED_NOW,
            error_message="boom",
        )

        result = client.synthesize_series("series_1", [BASE_ANALYSIS, failed], None)

        assert result.image_count == 2
        assert result.success_count == 1
        assert result.failure_count == 1

    def test_returns_error_text_in_report_when_the_model_raises(self) -> None:
        client = GeminiAnalysisClient(RaisingVisionModel("Network error"), now=fixed_clock)

        result = client.synthesize_series("series_1", [BASE_ANALYSIS], None)

        assert "Series synthesis failed" in result.report
        assert "Network error" in result.report
        assert result.disclaimer == DISCLAIMER


# ─── analyze_evolution ────────────────────────────────────────────────────────


class TestAnalyzeEvolution:
    def test_single_series_short_circuits_without_a_model_call(self) -> None:
        client, model = make_client(SAMPLE_EVOLUTION_RESPONSE)

        result = client.analyze_evolution([BASE_SUMMARY], None)

        assert result.progression == "SingleSeries"
        assert result.series_count == 1
        assert result.disclaimer == DISCLAIMER
        assert model.call_count == 0

    def test_calls_the_model_and_returns_temporal_analysis_for_multiple_series(self) -> None:
        client, model = make_client(SAMPLE_EVOLUTION_RESPONSE)
        second = make_series_summary(
            "series_2", primary_diagnosis="Resolving consolidation", report="Summary 2"
        )

        result = client.analyze_evolution([BASE_SUMMARY, second], None)

        assert model.call_count == 1
        assert result.series_count == 2
        assert "Temporal Evolution" in result.combined_report
        assert result.disclaimer == DISCLAIMER

    @pytest.mark.parametrize(
        ("response", "expected"),
        [
            ("Progression: Stable - no changes noted", "Stable"),
            ("Worsening over time, condition deteriorating", "Worsening"),
            ("Improving — patient shows significant improvement", "Improving"),
            ("No trend could be established from these sessions.", "Inconclusive"),
        ],
    )
    def test_maps_the_report_text_onto_a_progression(
        self, response: str, expected: str
    ) -> None:
        client, _ = make_client(response)
        second = make_series_summary("series_2")

        result = client.analyze_evolution([BASE_SUMMARY, second], None)

        assert result.progression == expected

    def test_passes_root_context_in_the_prompt_when_provided(self) -> None:
        client, model = make_client(SAMPLE_EVOLUTION_RESPONSE)
        second = make_series_summary("series_2")

        client.analyze_evolution([BASE_SUMMARY, second], "Patient had surgery in 2023")

        assert model.call_count == 1
        assert "Patient had surgery in 2023" in model.last_prompt

    def test_returns_error_text_in_combined_report_when_the_model_raises(self) -> None:
        client = GeminiAnalysisClient(RaisingVisionModel("API quota exceeded"), now=fixed_clock)
        second = make_series_summary("series_2")

        result = client.analyze_evolution([BASE_SUMMARY, second], None)

        assert "Evolution analysis failed" in result.combined_report
        assert "API quota exceeded" in result.combined_report
        assert result.progression == "Inconclusive"


# ─── image preparation + clock ────────────────────────────────────────────────


def test_prepare_image_downscales_to_the_max_edge(tmp_path: Path) -> None:
    from PIL import Image

    oversized = write_png(tmp_path / "big.png", size=(2048, 1024))

    part = prepare_image_for_gemini(str(oversized))

    with Image.open(io.BytesIO(part.data)) as prepared:
        assert prepared.size == (1024, 512)  # aspect ratio preserved, fits inside 1024²
    assert part.mime_type == "image/png"


def test_prepare_image_never_enlarges(tmp_path: Path) -> None:
    from PIL import Image

    small = write_png(tmp_path / "small.png", size=(16, 16))

    part = prepare_image_for_gemini(str(small))

    with Image.open(io.BytesIO(part.data)) as prepared:
        assert prepared.size == (16, 16)


def test_utc_now_iso_has_the_javascript_toisostring_shape() -> None:
    stamp = utc_now_iso()
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z", stamp)


# ─── with_timeout (TypeScript `describe("withTimeout")`) ──────────────────────


def test_with_timeout_returns_the_operations_value_when_it_wins_the_race() -> None:
    assert with_timeout(lambda: "ok", 1000, "fast op") == "ok"


def test_with_timeout_raises_a_labelled_timeout_error_when_the_operation_stalls() -> None:
    never_set = threading.Event()  # the operation blocks until the test releases it
    try:
        with pytest.raises(TimeoutError, match=r"stalled op timed out after 10ms"):
            with_timeout(never_set.wait, 10, "stalled op")
    finally:
        never_set.set()


def test_with_timeout_propagates_the_operations_own_exception_unchanged() -> None:
    def failing() -> str:
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="^boom$"):
        with_timeout(failing, 1000, "failing op")
