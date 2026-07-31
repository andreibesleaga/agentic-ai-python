"""Port of `tests/e2e/full-analysis.test.ts` — scenarios 1, 2, 3, 4, 7, 8 from
the TypeScript suite's `scenarios.md`.

Strategy, unchanged from the original: run the real LangGraph pipeline, the
real report writer and the real file scanner against a temporary directory.
The only substituted surface is the `GeminiClient` port.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from adapters.langgraph_agent import run_medical_imaging_agent
from domain.types import AnalyzeOptions, GraphState
from fakes import FakeGeminiClient, make_image_analysis, make_series_summary, write_png
from infrastructure.file_scanner import scan_input_directory
from infrastructure.report_writer import write_reports


def make_input_dir(root: Path, spec: dict[str, dict[str, object]]) -> Path:
    """`{"series_1": {"images": [...], "context_text": "..."}}` → a real tree of
    real (tiny) PNGs."""
    for series_id, series_spec in spec.items():
        series_dir = root / series_id
        for image_name in series_spec["images"]:  # type: ignore[union-attr]
            write_png(series_dir / str(image_name))
        context_text = series_spec.get("context_text")
        if context_text:
            (series_dir / "context.txt").write_text(str(context_text), encoding="utf-8")
    return root


def run_pipeline(
    input_dir: Path,
    output_dir: Path,
    client: FakeGeminiClient,
    series_filter: list[str] | None = None,
) -> GraphState:
    series = scan_input_directory(input_dir, series_filter)
    state = run_medical_imaging_agent(
        str(input_dir),
        str(output_dir),
        series,
        client,
        AnalyzeOptions(concurrency=2, verbose=False, series=series_filter),
    )
    state.report_paths = write_reports(state)
    return state


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def client() -> FakeGeminiClient:
    return FakeGeminiClient()


@pytest.fixture
def output_dir(tmp_path: Path) -> Path:
    return tmp_path / "output"


# ─── Scenario 1: single series, multiple images ───────────────────────────────


class TestScenario1SingleSeriesMultipleImages:
    @pytest.fixture
    def input_dir(self, tmp_path: Path) -> Path:
        return make_input_dir(
            tmp_path / "input",
            {"series_1": {"images": ["test_image_1.png", "test_image_2.png", "test_image_3.png"]}},
        )

    def test_writes_per_image_json_for_every_image(
        self, input_dir: Path, output_dir: Path, client: FakeGeminiClient
    ) -> None:
        state = run_pipeline(input_dir, output_dir, client)
        assert len(state.image_results) == 3

        for index in (1, 2, 3):
            json_path = output_dir / "series_1" / f"test_image_{index}_analysis.json"
            assert json_path.exists()
            parsed = read_json(json_path)
            assert parsed["status"] == "success"
            assert "educational" in parsed["disclaimer"]

    def test_writes_a_series_summary_with_id_and_disclaimer(
        self, input_dir: Path, output_dir: Path, client: FakeGeminiClient
    ) -> None:
        run_pipeline(input_dir, output_dir, client)

        summary_path = output_dir / "series_1" / "series_summary.md"
        assert summary_path.exists()
        markdown = summary_path.read_text(encoding="utf-8")
        assert "series_1" in markdown
        assert "educational" in markdown.lower()

    def test_writes_a_combined_report_and_a_single_series_evolution(
        self, input_dir: Path, output_dir: Path, client: FakeGeminiClient
    ) -> None:
        run_pipeline(input_dir, output_dir, client)

        combined = output_dir / "combined_diagnostic_report.md"
        assert combined.exists()
        assert "educational" in combined.read_text(encoding="utf-8").lower()

        evolution = read_json(output_dir / "evolution_analysis.json")
        assert evolution["progression"] == "SingleSeries"


# ─── Scenario 2: multiple series → temporal evolution ─────────────────────────


class TestScenario2MultipleSeriesTemporalEvolution:
    @pytest.fixture
    def input_dir(self, tmp_path: Path) -> Path:
        return make_input_dir(
            tmp_path / "input",
            {
                "series_1": {"images": ["test_image_1.png", "test_image_2.png"]},
                "series_2": {"images": ["test_image_1.png", "test_image_2.png"]},
            },
        )

    def test_produces_four_per_image_json_files_in_the_right_subdirectories(
        self, input_dir: Path, output_dir: Path, client: FakeGeminiClient
    ) -> None:
        run_pipeline(input_dir, output_dir, client)

        for series_id in ("series_1", "series_2"):
            for index in (1, 2):
                assert (output_dir / series_id / f"test_image_{index}_analysis.json").exists()

    def test_evolution_shows_two_series_and_is_not_single_series(
        self, input_dir: Path, output_dir: Path, client: FakeGeminiClient
    ) -> None:
        run_pipeline(input_dir, output_dir, client)

        evolution = read_json(output_dir / "evolution_analysis.json")
        assert evolution["seriesCount"] == 2
        assert evolution["progression"] != "SingleSeries"

    def test_combined_report_references_both_series(
        self, input_dir: Path, output_dir: Path, client: FakeGeminiClient
    ) -> None:
        run_pipeline(input_dir, output_dir, client)

        markdown = (output_dir / "combined_diagnostic_report.md").read_text(encoding="utf-8")
        assert "series_1" in markdown
        assert "series_2" in markdown


# ─── Scenario 3: context-file injection ───────────────────────────────────────


class TestScenario3ContextFileInjection:
    @pytest.fixture
    def input_dir(self, tmp_path: Path) -> Path:
        return make_input_dir(
            tmp_path / "input",
            {
                "series_1": {
                    "images": ["test_image_1.png", "test_image_2.png"],
                    "context_text": "Patient has known COPD",
                }
            },
        )

    def test_passes_the_context_file_contents_to_synthesize_series(
        self, input_dir: Path, output_dir: Path
    ) -> None:
        client = FakeGeminiClient(
            synthesize_series_fn=lambda series_id, _a, context: make_series_summary(
                series_id, text_context_used=bool(context)
            )
        )

        run_pipeline(input_dir, output_dir, client)

        assert len(client.synthesize_series_calls) == 1
        series_id, _analyses, context = client.synthesize_series_calls[0]
        assert series_id == "series_1"
        assert context is not None and "Patient has known COPD" in context

    def test_writes_text_context_used_true_into_the_series_summary(
        self, input_dir: Path, output_dir: Path
    ) -> None:
        client = FakeGeminiClient(
            synthesize_series_fn=lambda series_id, _a, context: make_series_summary(
                series_id, text_context_used=bool(context)
            )
        )

        state = run_pipeline(input_dir, output_dir, client)

        assert state.series_results[0].text_context_used is True
        markdown = (output_dir / "series_1" / "series_summary.md").read_text(encoding="utf-8")
        assert "**Context file used**: Yes" in markdown


# ─── Scenario 4: graceful degradation on image failure ────────────────────────


class TestScenario4GracefulDegradation:
    @pytest.fixture
    def input_dir(self, tmp_path: Path) -> Path:
        return make_input_dir(
            tmp_path / "input",
            {"series_1": {"images": ["test_image_1.png", "test_image_2.png", "test_image_3.png"]}},
        )

    @staticmethod
    def failing_client() -> FakeGeminiClient:
        def analyze(image_path: str, series_id: str):
            if Path(image_path).name.startswith("test_image_2"):
                return make_image_analysis(
                    image_path,
                    series_id,
                    status="error",
                    error_message="Simulated Gemini failure",
                    modality=None,
                    findings=None,
                    summary=None,
                )
            return make_image_analysis(image_path, series_id)

        return FakeGeminiClient(analyze_image_fn=analyze)

    def test_marks_the_failing_image_and_leaves_the_others_succeeding(
        self, input_dir: Path, output_dir: Path
    ) -> None:
        state = run_pipeline(input_dir, output_dir, self.failing_client())

        failed = next(
            r for r in state.image_results if Path(r.image_path).name.startswith("test_image_2")
        )
        assert failed.status == "error"
        assert failed.error_message

        others = [
            r.status
            for r in state.image_results
            if not Path(r.image_path).name.startswith("test_image_2")
        ]
        assert others == ["success", "success"]

    def test_still_writes_the_series_summary(self, input_dir: Path, output_dir: Path) -> None:
        run_pipeline(input_dir, output_dir, self.failing_client())

        assert (output_dir / "series_1" / "series_summary.md").exists()

    def test_the_failed_image_json_still_carries_the_disclaimer(
        self, input_dir: Path, output_dir: Path
    ) -> None:
        run_pipeline(input_dir, output_dir, self.failing_client())

        parsed = read_json(output_dir / "series_1" / "test_image_2_analysis.json")
        assert parsed["status"] == "error"
        assert "educational" in parsed["disclaimer"]


# ─── Scenario 7: --series filter flag ─────────────────────────────────────────


class TestScenario7SeriesFilterFlag:
    @pytest.fixture
    def input_dir(self, tmp_path: Path) -> Path:
        return make_input_dir(
            tmp_path / "input",
            {
                "series_1": {"images": ["test_image_1.png"]},
                "series_2": {"images": ["test_image_1.png"]},
                "series_3": {"images": ["test_image_1.png"]},
            },
        )

    def test_processes_only_the_named_series(
        self, input_dir: Path, output_dir: Path, client: FakeGeminiClient
    ) -> None:
        run_pipeline(input_dir, output_dir, client, ["series_1", "series_3"])

        assert (output_dir / "series_1" / "series_summary.md").exists()
        assert (output_dir / "series_3" / "series_summary.md").exists()
        assert not (output_dir / "series_2").exists()

    def test_limits_the_evolution_analysis_to_the_filtered_series(
        self, input_dir: Path, output_dir: Path, client: FakeGeminiClient
    ) -> None:
        state = run_pipeline(input_dir, output_dir, client, ["series_1", "series_3"])

        assert state.evolution_result is not None
        assert state.evolution_result.series_count == 2
        assert sorted(state.evolution_result.series_ids) == ["series_1", "series_3"]


# ─── Scenario 8: disclaimer on every output (the hard test) ───────────────────


class TestScenario8DisclaimerInEveryOutputFile:
    @pytest.fixture
    def input_dir(self, tmp_path: Path) -> Path:
        return make_input_dir(
            tmp_path / "input",
            {
                "series_1": {"images": ["test_image_1.png", "test_image_2.png"]},
                "series_2": {"images": ["test_image_1.png"]},
            },
        )

    def test_every_json_output_file_carries_a_non_empty_disclaimer(
        self, input_dir: Path, output_dir: Path, client: FakeGeminiClient
    ) -> None:
        run_pipeline(input_dir, output_dir, client)

        files = sorted(output_dir.rglob("*.json"))
        assert files
        for file in files:
            assert read_json(file).get("disclaimer")

    def test_every_markdown_output_file_contains_educational(
        self, input_dir: Path, output_dir: Path, client: FakeGeminiClient
    ) -> None:
        run_pipeline(input_dir, output_dir, client)

        files = sorted(output_dir.rglob("*.md"))
        assert files
        for file in files:
            assert "educational" in file.read_text(encoding="utf-8").lower()
