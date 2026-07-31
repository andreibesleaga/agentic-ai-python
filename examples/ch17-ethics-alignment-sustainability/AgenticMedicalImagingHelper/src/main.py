#!/usr/bin/env python3
"""AgenticMedicalImagingHelper — CLI entry point (port of `src/main/index.ts`).

    # zero-argument demo: synthetic images, offline model, temp workspace
    uv run python examples/ch17-.../AgenticMedicalImagingHelper/src/main.py

    # the real command
    uv run python examples/ch17-.../AgenticMedicalImagingHelper/src/main.py \\
        analyze ./input ./output --concurrency 3 --verbose

⚠️ This tool is for educational and informational purposes only. It is NOT a
medical device and NOT a substitute for professional diagnosis or treatment.
Every file it writes says so; so does every prompt it sends.

This module is the composition root and nothing else: it parses arguments,
reads the environment once, builds the vision model, and hands both to
`run_analyze`. Every decision worth testing lives below it.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from domain.types import AnalyzeOptions  # noqa: E402
from infrastructure.gemini_client import (  # noqa: E402
    DEFAULT_GEMINI_MODEL,
    OfflineVisionModel,
    make_vision_model,
)
from run_analyze import run_analyze  # noqa: E402

DEFAULT_CONCURRENCY = 5
DEMO_IMAGE_EDGE = 64


def load_env() -> None:
    """Mirrors the TypeScript `import 'dotenv/config'`: read this example's own
    .env if one exists. Absent file or absent package -> silent no-op, because
    the offline path needs neither."""
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - python-dotenv is a root dependency
        return
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="medical-imaging",
        description=(
            "AI-powered medical image analysis with temporal evolution tracking. "
            "Educational use only — not a diagnostic device."
        ),
    )
    subparsers = parser.add_subparsers(dest="command")
    analyze = subparsers.add_parser(
        "analyze", help="Analyze medical images from an input directory"
    )
    analyze.add_argument(
        "input_dir", help="Path to the input directory containing series sub-folders"
    )
    analyze.add_argument(
        "output_dir", nargs="?", help="Path to the output directory (default: ./output)"
    )
    analyze.add_argument(
        "-s", "--series", nargs="+", metavar="ID", help="Only process the named series IDs"
    )
    analyze.add_argument(
        "-c",
        "--concurrency",
        type=int,
        default=DEFAULT_CONCURRENCY,
        help=f"Max parallel Gemini API calls (default: {DEFAULT_CONCURRENCY})",
    )
    analyze.add_argument(
        "-v", "--verbose", action="store_true", help="Print progress information to stderr"
    )
    return parser


def main(argv: list[str]) -> int:
    load_env()
    args = build_parser().parse_args(argv)

    if args.command is None:
        return run_demo()

    api_key = os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")
    model_name = os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    options = AnalyzeOptions(
        concurrency=max(1, args.concurrency), verbose=args.verbose, series=args.series
    )
    model = make_vision_model(api_key, model_name)
    return run_analyze(args.input_dir, args.output_dir, options, model)


# ─── Zero-argument demo ───────────────────────────────────────────────────────


def write_demo_input(root: Path) -> None:
    """Two synthetic series of blank greyscale PNGs plus a context note. No
    patient data is involved, and none ever should be."""
    from PIL import Image

    for series_id, image_count in (("series_1", 2), ("series_2", 1)):
        series_dir = root / series_id
        series_dir.mkdir(parents=True, exist_ok=True)
        for index in range(1, image_count + 1):
            image = Image.new("L", (DEMO_IMAGE_EDGE, DEMO_IMAGE_EDGE), color=200 - 40 * index)
            image.save(series_dir / f"test_image_{index}.png")
        (series_dir / "context.txt").write_text(
            "Synthetic blank reference images for the offline demo. No patient data.\n",
            encoding="utf-8",
        )


def run_demo() -> int:
    """Run the whole pipeline over generated images with the offline model, so
    a bare `main.py` costs nothing, calls nothing, and cannot bill a key that
    happens to be in the environment."""
    workspace = Path(tempfile.mkdtemp(prefix="medical-imaging-demo-"))
    write_demo_input(workspace / "input")

    print(
        "Offline demo: 2 synthetic series, no model called, no key used.\n"
        f"Workspace: {workspace}\n"
        "Run `main.py analyze <dir>` with GOOGLE_API_KEY set for a live analysis.\n"
    )

    options = AnalyzeOptions(concurrency=2, verbose=True)
    exit_code = run_analyze(
        str(workspace / "input"), str(workspace / "output"), options, OfflineVisionModel()
    )

    print("\nReports written:")
    for path in sorted((workspace / "output").rglob("*")):
        if path.is_file():
            print(f"  {path.relative_to(workspace)}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
