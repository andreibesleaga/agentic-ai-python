"""Per-series use case — port of `src/application/aggregate-series.use-case.ts`.

The fan-in half of the pipeline: group every image result by its series,
attach that series' clinical-context file if one is readable, and ask the
model for one synthesis per series.
"""

from __future__ import annotations

from pathlib import Path

from domain.ports import GeminiClient
from domain.types import GraphState, ImageAnalysis, SeriesSummary


def aggregate_series_use_case(
    state: GraphState, gemini_client: GeminiClient
) -> list[SeriesSummary]:
    """One :class:`SeriesSummary` per series that produced image results."""
    context_paths = {series.series_id: series.text_context_path for series in state.series}

    grouped: dict[str, list[ImageAnalysis]] = {}
    for result in state.image_results:
        grouped.setdefault(result.series_id, []).append(result)

    return [
        gemini_client.synthesize_series(
            series_id, analyses, _read_context(context_paths.get(series_id))
        )
        for series_id, analyses in grouped.items()
    ]


def _read_context(context_path: str | None) -> str | None:
    """Clinical context is a nice-to-have: an unreadable file degrades the
    synthesis, it does not fail the run."""
    if not context_path:
        return None
    try:
        return Path(context_path).read_text(encoding="utf-8")
    except OSError:
        return None
