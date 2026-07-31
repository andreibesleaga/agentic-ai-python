"""Input-tree scanner — port of `src/infrastructure/file-scanner.ts`.

Discovers series folders under an input directory. A series is a direct child
directory holding at least one supported image; the first `.txt` file in it
(alphabetically) becomes that series' clinical-context file.

Ordering is fixed by sorting at every level, so two runs over the same tree
produce the same reports in the same order.
"""

from __future__ import annotations

import os
from pathlib import Path

from domain.errors import FileScanError
from domain.types import SUPPORTED_IMAGE_EXTENSIONS, SeriesInfo


def scan_input_directory(
    input_dir: str | os.PathLike[str], filter_series: list[str] | None = None
) -> list[SeriesInfo]:
    """Return one :class:`SeriesInfo` per non-empty series sub-folder,
    optionally restricted to the series ids in `filter_series`."""
    root = Path(input_dir).resolve()

    try:
        entries = sorted(root.iterdir())
    except OSError as exc:
        raise FileScanError(f"Input directory not found or not readable: {input_dir}") from exc

    series: list[SeriesInfo] = []
    for entry in entries:
        if not entry.is_dir():
            continue
        if filter_series and entry.name not in filter_series:
            continue
        series_dir = root / entry.name
        # Path-traversal protection: a series folder can only ever live
        # underneath the resolved input root.
        if not str(series_dir).startswith(str(root) + os.sep):
            raise FileScanError(f"Path traversal detected: {series_dir}")
        found = _scan_series(series_dir)
        if found is not None:
            series.append(found)

    return series


def _scan_series(series_dir: Path) -> SeriesInfo | None:
    """Collect one series' images and context file, or `None` when it holds no
    supported image (an empty folder is skipped, not an error)."""
    try:
        files = sorted(series_dir.iterdir())
    except OSError as exc:
        raise FileScanError(f"Cannot read series directory {series_dir}: {exc}") from exc

    image_paths: list[str] = []
    text_paths: list[str] = []
    for file in files:
        if not file.is_file():
            continue
        extension = file.suffix.lower()
        if extension in SUPPORTED_IMAGE_EXTENSIONS:
            image_paths.append(str(file))
        elif extension == ".txt":
            text_paths.append(str(file))

    if not image_paths:
        return None

    return SeriesInfo(
        series_id=series_dir.name,
        image_paths=image_paths,
        text_context_path=text_paths[0] if text_paths else None,
    )
