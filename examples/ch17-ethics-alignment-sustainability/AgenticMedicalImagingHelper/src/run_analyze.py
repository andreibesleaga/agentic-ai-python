"""The `analyze` command — port of `src/main/run-analyze.ts`.

Kept separate from `main.py` so tests can drive it directly, with an explicit
:class:`VisionModel` passed in, rather than parsing a command line and reading
the environment. Returns an exit code; it never calls `sys.exit`.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import TextIO

from adapters.langgraph_agent import run_medical_imaging_agent
from domain.errors import FileScanError
from domain.types import AnalyzeOptions, GraphState, SeriesInfo
from infrastructure.file_scanner import scan_input_directory
from infrastructure.gemini_client import GeminiAnalysisClient, VisionModel
from infrastructure.report_writer import write_reports

EXIT_OK = 0
EXIT_INPUT_UNREADABLE = 2
EXIT_NO_SERIES = 3
EXIT_PARTIAL_FAILURE = 4

OFFLINE_NOTICE = (
    "No GOOGLE_API_KEY (or GEMINI_API_KEY) set — running OFFLINE.\n"
    "Reports will contain a fixed placeholder, not an analysis of your images.\n"
)


def run_analyze(
    input_dir: str,
    output_dir: str | None,
    options: AnalyzeOptions,
    model: VisionModel,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Scan, analyze, write reports. See the README for the exit-code table.

    The streams are parameters (resolved at call time, never captured as
    defaults) so tests can read the CLI's output without redirecting the
    process's."""
    stdout = stdout if stdout is not None else sys.stdout
    stderr = stderr if stderr is not None else sys.stderr
    resolved_input = str(Path(input_dir).resolve())
    resolved_output = str(Path(output_dir or "output").resolve())

    def log(message: str) -> None:
        if options.verbose:
            stderr.write(f"[medical-imaging] {message}\n")

    if not model.live:
        stderr.write(OFFLINE_NOTICE)

    log(f"Scanning input directory: {resolved_input}")
    try:
        series = scan_input_directory(resolved_input, options.series)
    except FileScanError as exc:
        stderr.write(f"Error scanning input: {exc}\n")
        return EXIT_INPUT_UNREADABLE

    if not series:
        stderr.write(
            f"No image series found in: {resolved_input}\n"
            "Ensure sub-directories exist with .png/.jpg/.jpeg images.\n"
        )
        return EXIT_NO_SERIES

    state = _analyze(resolved_input, resolved_output, series, options, model, log)
    return _report_outcome(state, resolved_output, stdout, stderr)


def _analyze(
    input_dir: str,
    output_dir: str,
    series: list[SeriesInfo],
    options: AnalyzeOptions,
    model: VisionModel,
    log: Callable[[str], None],
) -> GraphState:
    """The happy path: run the graph, then write every report."""
    total_images = sum(len(s.image_paths) for s in series)
    log(f"Found {len(series)} series with {total_images} images total")

    root_context_text = read_root_context(input_dir)
    if root_context_text is not None:
        log("Root context file loaded")

    log("Starting agentic analysis pipeline...")
    state = run_medical_imaging_agent(
        input_dir, output_dir, series, GeminiAnalysisClient(model), options, root_context_text
    )

    log("Writing reports to output directory...")
    state.report_paths = write_reports(state)
    return state


def read_root_context(input_dir: str) -> str | None:
    """The first `.txt` file sitting beside the series folders — patient-level
    notes. Non-critical: an unreadable file means the run proceeds without it."""
    try:
        text_files = sorted(p for p in Path(input_dir).iterdir() if p.suffix == ".txt")
        if not text_files:
            return None
        return text_files[0].read_text(encoding="utf-8")
    except OSError:
        return None


def _report_outcome(
    state: GraphState, output_dir: str, stdout: TextIO, stderr: TextIO
) -> int:
    success_count = sum(1 for r in state.image_results if r.status == "success")
    fail_count = sum(1 for r in state.image_results if r.status == "error")
    report_paths = state.report_paths or []

    stdout.write(
        "\nAnalysis complete!\n"
        f"  Series processed:  {len(state.series_results)}\n"
        f"  Images analyzed:   {success_count} success, {fail_count} failed\n"
        f"  Reports written:   {len(report_paths)} files\n"
        f"  Output directory:  {output_dir}\n"
    )

    if fail_count > 0:
        stderr.write(
            f"Warning: {fail_count} image(s) failed to analyze. "
            "Check individual JSON files for details.\n"
        )
        return EXIT_PARTIAL_FAILURE
    return EXIT_OK
