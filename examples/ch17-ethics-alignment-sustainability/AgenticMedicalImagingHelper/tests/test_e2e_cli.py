"""Port of `tests/e2e/cli-errors.test.ts` — scenarios 5 and 6 — plus the exit
codes the TypeScript suite documents but does not assert (3 and 4), and the
argparse wiring.

`run_analyze` takes its streams and its vision model as parameters, so nothing
here monkeypatches `sys.stdout` or the environment the way the TypeScript
suite has to.
"""

from __future__ import annotations

import io
from pathlib import Path

from domain.types import AnalyzeOptions
from fakes import ScriptedVisionModel, write_png
from infrastructure.gemini_client import OfflineVisionModel
from main import build_parser, main
from run_analyze import (
    EXIT_INPUT_UNREADABLE,
    EXIT_NO_SERIES,
    EXIT_OK,
    EXIT_PARTIAL_FAILURE,
    read_root_context,
    run_analyze,
)


def capture() -> tuple[io.StringIO, io.StringIO]:
    return io.StringIO(), io.StringIO()


# ─── Scenario 5: no API key ───────────────────────────────────────────────────
#
# The TypeScript CLI exits 1 here. This port must satisfy the repo-wide
# offline-fallback invariant instead: with no key it runs the pipeline against
# the deterministic offline model, warns loudly on stderr, and exits 0.


class TestScenario5NoApiKey:
    def test_runs_offline_and_exits_zero_with_a_loud_stderr_warning(
        self, tmp_path: Path
    ) -> None:
        write_png(tmp_path / "input" / "series_1" / "scan.png")
        stdout, stderr = capture()

        code = run_analyze(
            str(tmp_path / "input"),
            str(tmp_path / "output"),
            AnalyzeOptions(concurrency=1),
            OfflineVisionModel(),
            stdout,
            stderr,
        )

        assert code == EXIT_OK
        assert "OFFLINE" in stderr.getvalue()
        assert "not an analysis of your images" in stderr.getvalue()

    def test_the_offline_reports_are_marked_as_placeholders(self, tmp_path: Path) -> None:
        write_png(tmp_path / "input" / "series_1" / "scan.png")
        stdout, stderr = capture()

        run_analyze(
            str(tmp_path / "input"),
            str(tmp_path / "output"),
            AnalyzeOptions(concurrency=1),
            OfflineVisionModel(),
            stdout,
            stderr,
        )

        analysis = (tmp_path / "output" / "series_1" / "scan_analysis.json").read_text()
        assert "OFFLINE MODE" in analysis
        assert "no vision model was called" in analysis
        assert "educational" in analysis

    def test_a_live_model_prints_no_offline_warning(self, tmp_path: Path) -> None:
        write_png(tmp_path / "input" / "series_1" / "scan.png")
        model = ScriptedVisionModel("### 2. Key Findings\n- ok\n")
        model.live = True
        stdout, stderr = capture()

        run_analyze(
            str(tmp_path / "input"),
            str(tmp_path / "output"),
            AnalyzeOptions(concurrency=1),
            model,
            stdout,
            stderr,
        )

        assert "OFFLINE" not in stderr.getvalue()


# ─── Scenario 6: missing input directory → exit 2 ─────────────────────────────


class TestScenario6MissingInputDirectory:
    def test_returns_exit_code_two_and_a_descriptive_error(self, tmp_path: Path) -> None:
        stdout, stderr = capture()

        code = run_analyze(
            str(tmp_path / "does-not-exist"),
            str(tmp_path / "output"),
            AnalyzeOptions(),
            OfflineVisionModel(),
            stdout,
            stderr,
        )

        assert code == EXIT_INPUT_UNREADABLE
        assert "not found" in stderr.getvalue().lower()

    def test_creates_no_output_files(self, tmp_path: Path) -> None:
        output_dir = tmp_path / "output"
        output_dir.mkdir()
        stdout, stderr = capture()

        run_analyze(
            str(tmp_path / "does-not-exist"),
            str(output_dir),
            AnalyzeOptions(),
            OfflineVisionModel(),
            stdout,
            stderr,
        )

        assert list(output_dir.iterdir()) == []


# ─── The remaining exit codes ─────────────────────────────────────────────────


class TestRemainingExitCodes:
    def test_an_input_directory_with_no_series_exits_three(self, tmp_path: Path) -> None:
        (tmp_path / "input").mkdir()
        stdout, stderr = capture()

        code = run_analyze(
            str(tmp_path / "input"),
            str(tmp_path / "output"),
            AnalyzeOptions(),
            OfflineVisionModel(),
            stdout,
            stderr,
        )

        assert code == EXIT_NO_SERIES
        assert "No image series found" in stderr.getvalue()

    def test_an_unreadable_image_exits_four_and_still_writes_reports(
        self, tmp_path: Path
    ) -> None:
        # A file with a .png extension that is not a PNG: the scanner accepts
        # it, Pillow rejects it, so exactly one image fails.
        series_dir = tmp_path / "input" / "series_1"
        write_png(series_dir / "good.png")
        (series_dir / "corrupt.png").write_text("not a png")
        stdout, stderr = capture()

        code = run_analyze(
            str(tmp_path / "input"),
            str(tmp_path / "output"),
            AnalyzeOptions(concurrency=1),
            OfflineVisionModel(),
            stdout,
            stderr,
        )

        assert code == EXIT_PARTIAL_FAILURE
        assert "1 image(s) failed" in stderr.getvalue()
        assert "1 success, 1 failed" in stdout.getvalue()
        # Graceful degradation: the failed image still gets a report file.
        assert (tmp_path / "output" / "series_1" / "corrupt_analysis.json").exists()

    def test_verbose_logs_progress_to_stderr(self, tmp_path: Path) -> None:
        write_png(tmp_path / "input" / "series_1" / "scan.png")
        stdout, stderr = capture()

        run_analyze(
            str(tmp_path / "input"),
            str(tmp_path / "output"),
            AnalyzeOptions(concurrency=1, verbose=True),
            OfflineVisionModel(),
            stdout,
            stderr,
        )

        assert "[medical-imaging] Scanning input directory" in stderr.getvalue()
        assert "Found 1 series with 1 images total" in stderr.getvalue()

    def test_quiet_by_default(self, tmp_path: Path) -> None:
        write_png(tmp_path / "input" / "series_1" / "scan.png")
        stdout, stderr = capture()

        run_analyze(
            str(tmp_path / "input"),
            str(tmp_path / "output"),
            AnalyzeOptions(concurrency=1),
            OfflineVisionModel(),
            stdout,
            stderr,
        )

        assert "[medical-imaging]" not in stderr.getvalue()


# ─── Root-level context file ──────────────────────────────────────────────────


class TestRootContext:
    def test_reads_the_first_txt_file_beside_the_series_folders(self, tmp_path: Path) -> None:
        (tmp_path / "b_notes.txt").write_text("second", encoding="utf-8")
        (tmp_path / "a_notes.txt").write_text("first", encoding="utf-8")

        assert read_root_context(str(tmp_path)) == "first"

    def test_returns_none_when_there_is_no_root_context(self, tmp_path: Path) -> None:
        assert read_root_context(str(tmp_path)) is None

    def test_returns_none_when_the_directory_is_missing(self, tmp_path: Path) -> None:
        assert read_root_context(str(tmp_path / "nope")) is None


# ─── argparse wiring ──────────────────────────────────────────────────────────


class TestCliParsing:
    def test_no_subcommand_means_demo_mode(self) -> None:
        assert build_parser().parse_args([]).command is None

    def test_analyze_accepts_input_output_and_flags(self) -> None:
        args = build_parser().parse_args(
            ["analyze", "./in", "./out", "-s", "series_1", "series_3", "-c", "3", "-v"]
        )

        assert args.command == "analyze"
        assert args.input_dir == "./in"
        assert args.output_dir == "./out"
        assert args.series == ["series_1", "series_3"]
        assert args.concurrency == 3
        assert args.verbose is True

    def test_analyze_defaults(self) -> None:
        args = build_parser().parse_args(["analyze", "./in"])

        assert args.output_dir is None
        assert args.series is None
        assert args.concurrency == 5
        assert args.verbose is False

    def test_main_analyze_runs_the_pipeline_keyless(
        self, tmp_path: Path, monkeypatch, capsys
    ) -> None:
        monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        write_png(tmp_path / "input" / "series_1" / "scan.png")

        code = main(["analyze", str(tmp_path / "input"), str(tmp_path / "output")])

        assert code == EXIT_OK
        assert "Analysis complete!" in capsys.readouterr().out
        assert (tmp_path / "output" / "combined_diagnostic_report.md").exists()

    def test_main_with_no_arguments_runs_the_offline_demo(self, capsys) -> None:
        code = main([])

        output = capsys.readouterr().out
        assert code == EXIT_OK
        assert "Offline demo" in output
        assert "combined_diagnostic_report.md" in output
