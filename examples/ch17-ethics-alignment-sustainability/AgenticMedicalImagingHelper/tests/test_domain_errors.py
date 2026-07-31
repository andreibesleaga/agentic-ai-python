"""Port of `tests/unit/domain/errors.test.ts` — the three named domain errors.

TypeScript asserts `err.name`; the Python equivalent is the class name, and
`err.cause` maps onto `__cause__`.
"""

from __future__ import annotations

from domain.errors import FileScanError, ImageAnalysisError, MissingApiKeyError


class TestMissingApiKeyError:
    def test_has_correct_name_and_message(self) -> None:
        error = MissingApiKeyError()
        assert type(error).__name__ == "MissingApiKeyError"
        assert "GOOGLE_API_KEY" in str(error)
        assert isinstance(error, Exception)


class TestFileScanError:
    def test_has_correct_name_and_message(self) -> None:
        error = FileScanError("Could not read /some/path")
        assert type(error).__name__ == "FileScanError"
        assert str(error) == "Could not read /some/path"
        assert isinstance(error, Exception)


class TestImageAnalysisError:
    def test_has_correct_name_message_image_path_and_cause(self) -> None:
        cause = OSError("ENOENT: no such file")
        error = ImageAnalysisError("/patient/scan.png", cause)

        assert type(error).__name__ == "ImageAnalysisError"
        assert error.image_path == "/patient/scan.png"
        assert "/patient/scan.png" in str(error)
        assert "ENOENT: no such file" in str(error)
        assert error.__cause__ is cause
        assert isinstance(error, Exception)
