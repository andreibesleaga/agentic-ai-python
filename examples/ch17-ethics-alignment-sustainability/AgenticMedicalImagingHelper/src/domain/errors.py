"""Domain errors — port of the TypeScript `src/domain/errors.ts`.

Three named failures the CLI maps onto distinct exit codes. Everything else in
the pipeline degrades into data (a ``status="error"`` :class:`ImageAnalysis`,
an error string inside a report) rather than raising: a half-analysed series
still has to produce reviewable files carrying the disclaimer.
"""

from __future__ import annotations


class MissingApiKeyError(Exception):
    """Raised when a live run is requested without a Gemini key."""

    def __init__(self) -> None:
        super().__init__("GOOGLE_API_KEY is required. Set it in your environment or .env file.")


class FileScanError(Exception):
    """Raised when the input tree cannot be read or looks like path traversal."""


class ImageAnalysisError(Exception):
    """Wraps a per-image failure, keeping the path that caused it."""

    def __init__(self, image_path: str, cause: Exception) -> None:
        super().__init__(f"Failed to analyze image: {image_path} — {cause}")
        self.image_path = image_path
        self.__cause__ = cause
