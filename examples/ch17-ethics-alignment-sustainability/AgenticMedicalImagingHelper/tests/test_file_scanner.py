"""Port of `tests/unit/infrastructure/file-scanner.test.ts`.

The TypeScript suite builds its tree in `beforeAll`; here a module-scoped
fixture over pytest's `tmp_path_factory` does the same, so nothing is written
inside the repo.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from domain.errors import FileScanError
from infrastructure.file_scanner import scan_input_directory


@pytest.fixture(scope="module")
def input_tree(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("medical-test-")

    # series_1: two supported images, one unsupported file, one context file
    (root / "series_1").mkdir()
    (root / "series_1" / "image_001.png").write_text("PNG")
    (root / "series_1" / "image_002.jpg").write_text("JPG")
    (root / "series_1" / "ignored.dicom").write_text("DICOM")
    (root / "series_1" / "context.txt").write_text("Patient notes")

    # series_2: images only, and an upper-case extension
    (root / "series_2").mkdir()
    (root / "series_2" / "scan.JPEG").write_text("JPEG")

    # an empty series, and a file at the root — both ignored
    (root / "series_empty").mkdir()
    (root / "root-file.txt").write_text("root context")

    return root


def test_discovers_all_series_sub_folders(input_tree: Path) -> None:
    series_ids = [s.series_id for s in scan_input_directory(input_tree)]
    assert "series_1" in series_ids
    assert "series_2" in series_ids


def test_excludes_empty_series_folders(input_tree: Path) -> None:
    series_ids = [s.series_id for s in scan_input_directory(input_tree)]
    assert "series_empty" not in series_ids


def test_collects_only_supported_image_extensions(input_tree: Path) -> None:
    series_1 = next(s for s in scan_input_directory(input_tree) if s.series_id == "series_1")
    basenames = [Path(p).name for p in series_1.image_paths]
    assert len(series_1.image_paths) == 2
    assert "image_001.png" in basenames
    assert "image_002.jpg" in basenames
    assert "ignored.dicom" not in basenames


def test_detects_txt_context_file_in_series_folder(input_tree: Path) -> None:
    series_1 = next(s for s in scan_input_directory(input_tree) if s.series_id == "series_1")
    assert series_1.text_context_path is not None
    assert series_1.text_context_path.endswith("context.txt")


def test_text_context_path_is_none_when_no_txt_file(input_tree: Path) -> None:
    series_2 = next(s for s in scan_input_directory(input_tree) if s.series_id == "series_2")
    assert series_2.text_context_path is None


def test_handles_case_insensitive_image_extensions(input_tree: Path) -> None:
    series_2 = next(s for s in scan_input_directory(input_tree) if s.series_id == "series_2")
    assert len(series_2.image_paths) == 1
    assert Path(series_2.image_paths[0]).name == "scan.JPEG"


def test_raises_file_scan_error_when_input_directory_does_not_exist() -> None:
    with pytest.raises(FileScanError):
        scan_input_directory("/nonexistent/path/xyz")


def test_filters_series_by_name_when_filter_series_is_provided(input_tree: Path) -> None:
    results = scan_input_directory(input_tree, ["series_1"])
    assert len(results) == 1
    assert results[0].series_id == "series_1"


def test_rejects_when_input_directory_does_not_exist_enoent() -> None:
    with pytest.raises(FileScanError):
        scan_input_directory("/tmp/does-not-exist-xyz123")


def test_returns_image_paths_as_absolute_paths(input_tree: Path) -> None:
    for series in scan_input_directory(input_tree):
        for image_path in series.image_paths:
            assert Path(image_path).is_absolute()


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores directory permissions")
def test_raises_file_scan_error_when_a_series_sub_directory_cannot_be_read(
    tmp_path: Path,
) -> None:
    series_dir = tmp_path / "locked_series"
    series_dir.mkdir()
    (series_dir / "image.png").write_text("PNG")
    series_dir.chmod(0o000)
    try:
        with pytest.raises(FileScanError):
            scan_input_directory(tmp_path)
    finally:
        series_dir.chmod(0o755)
