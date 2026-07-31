"""The safety contract, pinned.

Chapter 17's non-negotiable is that the medical caveats survive every edit.
The disclaimer text, the "not a substitute for professional diagnosis"
sentence, the mandatory-review sentence, the confidence-level instructions in
the prompts, and the two report footers are all reproduced verbatim from the
TypeScript original — and asserted here so a refactor cannot quietly soften
one of them.

If one of these fails, the fix is to restore the text, not to update the test.
"""

from __future__ import annotations

import pytest
from domain.types import DISCLAIMER, MAX_CONTEXT_LENGTH, ImageAnalysis, TemporalAnalysis
from fakes import FIXED_NOW, make_series_summary, make_temporal
from infrastructure.gemini_client import (
    IMAGE_ANALYSIS_PROMPT,
    build_evolution_prompt,
    build_series_prompt,
)
from infrastructure.report_writer import (
    GENERATOR_FOOTER,
    build_combined_markdown,
    build_series_markdown,
)

EXPECTED_DISCLAIMER = (
    "⚠️ DISCLAIMER: This analysis is AI-generated for educational and informational purposes only. "
    "It is NOT a substitute for professional medical diagnosis or treatment. "
    "All findings must be reviewed by a qualified healthcare professional before any clinical "
    "decision is made."
)

ALL_PROMPTS = [
    IMAGE_ANALYSIS_PROMPT,
    build_series_prompt("series_1", 2, "analyses"),
    build_evolution_prompt(2, "summaries"),
]


class TestTheDisclaimerText:
    def test_is_verbatim_the_published_wording(self) -> None:
        assert DISCLAIMER == EXPECTED_DISCLAIMER

    @pytest.mark.parametrize(
        "phrase",
        [
            "educational and informational purposes only",
            "NOT a substitute for professional medical diagnosis or treatment",
            "must be reviewed by a qualified healthcare professional",
            "before any clinical decision is made",
        ],
    )
    def test_keeps_each_load_bearing_phrase(self, phrase: str) -> None:
        assert phrase in DISCLAIMER


class TestEveryPromptCarriesIt:
    @pytest.mark.parametrize("prompt", ALL_PROMPTS)
    def test_every_prompt_ends_with_the_disclaimer(self, prompt: str) -> None:
        assert prompt.endswith(DISCLAIMER)

    def test_the_image_prompt_keeps_its_five_sections(self) -> None:
        for heading in (
            "### 1. Image Type & Region",
            "### 2. Key Findings",
            "### 3. Diagnostic Assessment",
            "### 4. Patient-Friendly Explanation",
            "### 5. Research Context",
        ):
            assert heading in IMAGE_ANALYSIS_PROMPT

    def test_the_image_prompt_keeps_its_uncertainty_instructions(self) -> None:
        assert "Rate severity: Normal/Mild/Moderate/Severe" in IMAGE_ANALYSIS_PROMPT
        assert "Provide primary diagnosis with confidence level" in IMAGE_ANALYSIS_PROMPT
        assert "List differential diagnoses in order of likelihood" in IMAGE_ANALYSIS_PROMPT
        assert "Note any critical or urgent findings" in IMAGE_ANALYSIS_PROMPT

    def test_the_series_prompt_keeps_its_confidence_scale(self) -> None:
        prompt = build_series_prompt("series_1", 2, "analyses")
        assert "Primary diagnosis with confidence level (High/Medium/Low)" in prompt
        assert "Discrepancies between views (and possible explanations)" in prompt

    def test_the_evolution_prompt_keeps_its_progression_scale(self) -> None:
        prompt = build_evolution_prompt(2, "summaries")
        assert "Overall progression trend (Improving/Stable/Worsening/Inconclusive)" in prompt
        assert "Forecasted evolution without treatment" in prompt


class TestEveryOutputTypeCarriesIt:
    def test_the_disclaimer_is_the_default_on_every_output_dataclass(self) -> None:
        """Constructing an output without a disclaimer is impossible: the
        default is the constant, which is how the TypeScript version's
        type-level requirement is expressed here."""
        image = ImageAnalysis(
            image_path="/tmp/a.png", series_id="s", status="success", processed_at=FIXED_NOW
        )
        assert image.disclaimer == DISCLAIMER
        assert make_series_summary("s").disclaimer == DISCLAIMER
        assert make_temporal().disclaimer == DISCLAIMER

    def test_the_series_report_leads_with_the_disclaimer(self) -> None:
        markdown = build_series_markdown(make_series_summary("series_1"))
        title, blank, quote, *_ = markdown.split("\n")
        assert title == "# Series Analysis: series_1"
        assert blank == ""
        # The notice sits above every finding — a reader cannot reach the
        # diagnosis without passing it.
        assert quote == f"> {DISCLAIMER}"

    def test_the_combined_report_leads_with_the_disclaimer(self) -> None:
        markdown = build_combined_markdown(make_temporal())
        title, blank, quote, *_ = markdown.split("\n")
        assert title == "# Combined Diagnostic Report"
        assert blank == ""
        assert quote == f"> {DISCLAIMER}"

    def test_the_combined_report_repeats_the_notice_in_its_footer(self) -> None:
        markdown = build_combined_markdown(make_temporal())
        assert GENERATOR_FOOTER in markdown
        assert (
            "*This report is AI-generated for educational purposes only. "
            "Professional clinical review required.*" in markdown
        )

    def test_the_generator_footer_says_educational_use_only(self) -> None:
        assert GENERATOR_FOOTER == (
            "*Generated by AgenticMedicalImagingHelper v1.0.0 | Educational use only*"
        )

    def test_a_failed_analysis_still_carries_the_disclaimer(self) -> None:
        failed = ImageAnalysis(
            image_path="/tmp/a.png",
            series_id="s",
            status="error",
            processed_at=FIXED_NOW,
            error_message="provider down",
        )
        assert failed.disclaimer == DISCLAIMER

    def test_the_single_series_notice_explains_why_there_is_no_trend(self) -> None:
        """Not a disclaimer, but the same family: an honest statement of what
        the tool could not determine."""
        from infrastructure.gemini_client import GeminiAnalysisClient, OfflineVisionModel

        client = GeminiAnalysisClient(OfflineVisionModel(), now=lambda: FIXED_NOW)
        result: TemporalAnalysis = client.analyze_evolution([make_series_summary("s1")], None)

        assert result.progression == "SingleSeries"
        assert result.forecasted_evolution == (
            "Only one series available — temporal analysis requires multiple sessions."
        )


class TestContextTruncation:
    def test_the_published_limit_is_2000_characters(self) -> None:
        assert MAX_CONTEXT_LENGTH == 2000

    def test_both_context_carrying_prompts_truncate(self) -> None:
        long_context = "X" * 5000

        assert build_series_prompt("s", 1, "a", long_context).count("X") == MAX_CONTEXT_LENGTH
        assert build_evolution_prompt(2, "s", long_context).count("X") == MAX_CONTEXT_LENGTH
