"""Ports the outer rings must satisfy.

The TypeScript original declares the `GeminiClient` interface next to its
implementation, in `infrastructure/`, and gets away with it because
`import type` is erased at compile time. In Python an import is real, so the
interface lives here instead — in the innermost ring, where `application` and
`infrastructure` both point *inward* at it and neither points at the other.

That is the whole reason the end-to-end tests can inject a fake model client
without importing Pillow, `google-genai`, or a single line of network code.
"""

from __future__ import annotations

from typing import Protocol

from domain.types import ImageAnalysis, SeriesSummary, TemporalAnalysis


class GeminiClient(Protocol):
    """The three model-backed operations the use cases are allowed to call.

    Every method returns a value and none of them raises: a failure is data
    (``status="error"``, or an error string inside a report), because a
    half-finished analysis still has to produce reviewable files.
    """

    def analyze_image(self, image_path: str, series_id: str) -> ImageAnalysis: ...

    def synthesize_series(
        self, series_id: str, analyses: list[ImageAnalysis], text_context: str | None
    ) -> SeriesSummary: ...

    def analyze_evolution(
        self, summaries: list[SeriesSummary], root_context: str | None
    ) -> TemporalAnalysis: ...
