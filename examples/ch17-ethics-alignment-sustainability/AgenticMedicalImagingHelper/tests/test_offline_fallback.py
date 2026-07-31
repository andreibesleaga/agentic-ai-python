"""The offline-fallback invariant — this repo's rule, with no TypeScript
counterpart (there, a missing key exits 1 and the tool refuses to run).

Three arms:
  - no key                  → the deterministic offline model;
  - a key                   → the real Gemini transport, wrapped;
  - a key whose call raises  → the *same* deterministic output, never a crash
                               and never a leaked provider error.

Plus the safety property that matters more than any of them: the canned
offline text must be unmistakably *not* a diagnosis.

Note the shape of the third arm's test — `FallbackVisionModel` takes its
primary as a constructor argument, so the failure is injected, not
monkeypatched onto the SDK.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from domain.types import DISCLAIMER
from fakes import RaisingVisionModel, ScriptedVisionModel, fixed_clock, write_png
from infrastructure.gemini_client import (
    OFFLINE_EVOLUTION_RESPONSE,
    OFFLINE_IMAGE_RESPONSE,
    OFFLINE_SERIES_RESPONSE,
    FallbackVisionModel,
    GeminiAnalysisClient,
    GeminiVisionModel,
    ImagePart,
    OfflineVisionModel,
    extract_diagnosis,
    extract_modality,
    extract_progression,
    make_vision_model,
)

PNG_PART = ImagePart(b"\x89PNG", "image/png")
EVOLUTION_PROMPT = "You are a medical imaging specialist analyzing disease progression across 2"


class TestModelSelection:
    def test_no_key_selects_the_offline_model(self) -> None:
        model = make_vision_model(None)
        assert isinstance(model, OfflineVisionModel)
        assert model.live is False

    def test_an_empty_key_selects_the_offline_model(self) -> None:
        assert isinstance(make_vision_model(""), OfflineVisionModel)

    def test_a_key_selects_the_wrapped_real_transport(self) -> None:
        model = make_vision_model("test-key-not-used", "gemini-2.5-flash")
        assert isinstance(model, FallbackVisionModel)
        assert isinstance(model._primary, GeminiVisionModel)
        assert model.live is True


class TestFallbackOnProviderFailure:
    """A key is present, but the provider call raises. The wrapper must return
    the same canned text the keyless path returns."""

    @staticmethod
    def broken() -> FallbackVisionModel:
        return FallbackVisionModel(RaisingVisionModel("503 Service Unavailable: upstream quota"))

    def test_an_image_call_degrades_to_the_canned_analysis(self) -> None:
        assert self.broken().generate("prompt", PNG_PART) == OFFLINE_IMAGE_RESPONSE

    def test_a_series_call_degrades_to_the_canned_synthesis(self) -> None:
        assert self.broken().generate("synthesizing findings") == OFFLINE_SERIES_RESPONSE

    def test_an_evolution_call_degrades_to_the_canned_evolution(self) -> None:
        assert self.broken().generate(EVOLUTION_PROMPT) == OFFLINE_EVOLUTION_RESPONSE

    def test_a_working_primary_is_passed_straight_through(self) -> None:
        model = FallbackVisionModel(ScriptedVisionModel("real answer"))
        assert model.generate("prompt") == "real answer"

    def test_the_provider_error_text_never_reaches_the_output(self, tmp_path: Path) -> None:
        image = write_png(tmp_path / "scan.png")
        client = GeminiAnalysisClient(self.broken(), now=fixed_clock)

        result = client.analyze_image(str(image), "series_1")

        assert result.status == "success"
        assert result.raw_response is not None
        assert "503" not in result.raw_response
        assert "quota" not in result.raw_response

    def test_a_whole_offline_pipeline_matches_the_degraded_one(self, tmp_path: Path) -> None:
        """The invariant in one assertion: keyless output and degraded-live
        output are byte-identical."""
        image = str(write_png(tmp_path / "scan.png"))

        keyless = GeminiAnalysisClient(OfflineVisionModel(), now=fixed_clock)
        degraded = GeminiAnalysisClient(self.broken(), now=fixed_clock)

        assert keyless.analyze_image(image, "s1") == degraded.analyze_image(image, "s1")


class TestOfflineTextIsSafe:
    """The canned text is medical-adjacent output that no model produced. It
    must not read like an analysis of anything."""

    ALL_RESPONSES = [OFFLINE_IMAGE_RESPONSE, OFFLINE_SERIES_RESPONSE, OFFLINE_EVOLUTION_RESPONSE]

    @pytest.mark.parametrize("text", ALL_RESPONSES)
    def test_every_canned_response_carries_the_disclaimer(self, text: str) -> None:
        assert DISCLAIMER in text

    @pytest.mark.parametrize("text", ALL_RESPONSES)
    def test_every_canned_response_says_no_model_was_called(self, text: str) -> None:
        lowered = text.lower()
        assert "no model was called" in lowered or "offline" in lowered

    def test_the_canned_image_response_asserts_no_modality(self) -> None:
        assert extract_modality(OFFLINE_IMAGE_RESPONSE) is None

    def test_the_canned_series_response_offers_no_diagnosis(self) -> None:
        assert "not assessed offline" in extract_diagnosis(OFFLINE_SERIES_RESPONSE)

    def test_the_canned_evolution_reports_an_inconclusive_progression(self) -> None:
        assert extract_progression(OFFLINE_EVOLUTION_RESPONSE) == "Inconclusive"

    def test_the_offline_model_is_deterministic(self, tmp_path: Path) -> None:
        image = str(write_png(tmp_path / "scan.png"))
        client = GeminiAnalysisClient(OfflineVisionModel(), now=fixed_clock)

        assert client.analyze_image(image, "series_1") == client.analyze_image(image, "series_1")

    def test_the_offline_model_routes_on_the_kind_of_call(self) -> None:
        model = OfflineVisionModel()
        assert model.generate("anything", PNG_PART) == OFFLINE_IMAGE_RESPONSE
        assert model.generate(EVOLUTION_PROMPT) == OFFLINE_EVOLUTION_RESPONSE
        assert model.generate("synthesizing findings from 2 images") == OFFLINE_SERIES_RESPONSE
