"""Port of `tests/unit/infrastructure/report-writer.test.ts`.

Everything is written under pytest's `tmp_path`; nothing ever lands in the
repo tree. The two disclaimer cases are the §17 contract in test form.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from domain.types import DISCLAIMER, GraphState
from fakes import make_image_analysis, make_series_summary, make_temporal
from infrastructure.report_writer import write_reports


def make_state(output_dir: Path, **overrides: object) -> GraphState:
    return GraphState(input_dir="/tmp/in", output_dir=str(output_dir), **overrides)  # type: ignore[arg-type]


def make_evolution():
    return make_temporal(
        progression="Stable",
        series_count=2,
        series_ids=["series_1", "series_2"],
        forecasted_evolution="Expected to remain stable",
        treatment_recommendations=["Routine follow-up"],
        combined_report="# Evolution\n\nStable across sessions.",
    )


def test_creates_output_directory_if_it_does_not_exist(tmp_path: Path) -> None:
    new_output = tmp_path / "new-subdir"
    write_reports(make_state(new_output))
    assert new_output.is_dir()


def test_writes_per_image_json_files_in_the_correct_subdirectory(tmp_path: Path) -> None:
    image_path = "/tmp/in/series_1/image_001.png"
    write_reports(make_state(tmp_path, image_results=[make_image_analysis(image_path, "series_1")]))

    content = json.loads((tmp_path / "series_1" / "image_001_analysis.json").read_text())
    assert content["status"] == "success"
    assert content["seriesId"] == "series_1"
    assert content["disclaimer"] == DISCLAIMER


def test_writes_per_series_markdown_summary_files(tmp_path: Path) -> None:
    summary = make_series_summary("series_1", report="# series_1 Summary\n\nNormal findings.")
    write_reports(make_state(tmp_path, series_results=[summary]))

    content = (tmp_path / "series_1" / "series_summary.md").read_text()
    assert "series_1 Summary" in content
    assert DISCLAIMER in content


def test_writes_evolution_analysis_json_when_evolution_result_is_present(tmp_path: Path) -> None:
    write_reports(make_state(tmp_path, evolution_result=make_evolution()))

    content = json.loads((tmp_path / "evolution_analysis.json").read_text())
    assert content["progression"] == "Stable"
    assert content["disclaimer"] == DISCLAIMER


def test_writes_combined_diagnostic_report_when_evolution_result_is_present(
    tmp_path: Path,
) -> None:
    write_reports(make_state(tmp_path, evolution_result=make_evolution()))

    content = (tmp_path / "combined_diagnostic_report.md").read_text()
    assert "Evolution" in content
    assert DISCLAIMER in content


def test_returns_an_array_of_written_file_paths(tmp_path: Path) -> None:
    state = make_state(
        tmp_path,
        image_results=[make_image_analysis("/tmp/in/series_2/scan.png", "series_2")],
        series_results=[make_series_summary("series_2")],
        evolution_result=make_evolution(),
    )
    paths = write_reports(state)

    assert isinstance(paths, list)
    assert len(paths) > 0
    assert all(isinstance(p, str) for p in paths)


def test_disclaimer_appears_in_every_markdown_output_file(tmp_path: Path) -> None:
    state = make_state(
        tmp_path,
        series_results=[make_series_summary("series_1")],
        evolution_result=make_evolution(),
    )
    write_reports(state)

    series_md = (tmp_path / "series_1" / "series_summary.md").read_text()
    combined_md = (tmp_path / "combined_diagnostic_report.md").read_text()
    assert "AI-generated" in series_md
    assert "educational purposes only" in combined_md


def test_renders_yes_for_text_context_used_true(tmp_path: Path) -> None:
    summary = make_series_summary("series_ctx", text_context_used=True)
    write_reports(make_state(tmp_path, series_results=[summary]))

    content = (tmp_path / "series_ctx" / "series_summary.md").read_text()
    assert "**Context file used**: Yes" in content


def test_renders_fallback_when_consistent_findings_is_empty(tmp_path: Path) -> None:
    summary = make_series_summary("series_nof", consistent_findings=[])
    write_reports(make_state(tmp_path, series_results=[summary]))

    content = (tmp_path / "series_nof" / "series_summary.md").read_text()
    assert "_No consistent findings extracted_" in content


def test_renders_fallback_when_treatment_recommendations_is_empty(tmp_path: Path) -> None:
    evolution = replace(make_evolution(), treatment_recommendations=[])
    write_reports(make_state(tmp_path, evolution_result=evolution))

    content = (tmp_path / "combined_diagnostic_report.md").read_text()
    assert "_See full report above_" in content


def test_renders_non_empty_differentials_and_discrepancies(tmp_path: Path) -> None:
    summary = make_series_summary(
        "series_dx",
        differential_diagnoses=["Pneumonia", "Emphysema"],
        discrepancies=["PA view shows opacity absent on lateral view"],
    )
    write_reports(make_state(tmp_path, series_results=[summary]))

    content = (tmp_path / "series_dx" / "series_summary.md").read_text()
    assert "1. Pneumonia" in content
    assert "2. Emphysema" in content
    assert "PA view shows opacity absent on lateral view" in content


def test_json_keys_are_camel_case_and_none_fields_are_omitted(tmp_path: Path) -> None:
    """Python-only: the snake_case → camelCase boundary the TypeScript version
    gets for free. `errorMessage` must be absent on a successful analysis."""
    analysis = make_image_analysis("/tmp/in/series_1/img.png", "series_1")
    write_reports(make_state(tmp_path, image_results=[analysis]))

    content = json.loads((tmp_path / "series_1" / "img_analysis.json").read_text())
    assert "imagePath" in content
    assert "processedAt" in content
    assert "rawResponse" in content
    assert "image_path" not in content
    assert "errorMessage" not in content


def test_rejects_a_non_dataclass_payload() -> None:
    """The serialiser is a boundary, so it refuses anything that is not one of
    the domain's dataclasses rather than silently emitting a bare dict."""
    from infrastructure.report_writer import _json_dict

    with pytest.raises(TypeError):
        _json_dict({"seriesId": "series_1"})
