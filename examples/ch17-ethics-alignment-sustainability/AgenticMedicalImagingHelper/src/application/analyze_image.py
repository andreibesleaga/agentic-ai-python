"""Per-image use case — port of `src/application/analyze-image.use-case.ts`.

One line of orchestration, kept as its own use case because it is the unit the
graph fans out over: every `Send` in the LangGraph adapter lands here.
"""

from __future__ import annotations

from domain.ports import GeminiClient
from domain.types import ImageAnalysis


def analyze_image_use_case(
    image_path: str, series_id: str, gemini_client: GeminiClient
) -> ImageAnalysis:
    """Analyze a single medical image. Always returns an
    :class:`ImageAnalysis` — a failure arrives as ``status="error"``, never as
    an exception, so one bad image cannot abort a patient's whole series."""
    return gemini_client.analyze_image(image_path, series_id)
