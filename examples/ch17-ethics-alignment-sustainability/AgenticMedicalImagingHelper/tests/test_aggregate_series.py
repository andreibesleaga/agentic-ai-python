"""Port of `tests/unit/application/aggregate-series.test.ts`.

The use case is exercised over :class:`FakeGeminiClient` injected as a
parameter — no monkeypatching, because the port is a constructor argument all
the way down.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from application.aggregate_series import aggregate_series_use_case
from domain.types import GraphState, SeriesInfo
from fakes import FakeGeminiClient, make_image_analysis, make_series_summary


@pytest.fixture
def context_file(tmp_path: Path) -> Path:
    path = tmp_path / "context.txt"
    path.write_text("Patient has COPD. History of smoking.", encoding="utf-8")
    return path


def make_state(**overrides: object) -> GraphState:
    return GraphState(input_dir="/tmp/in", output_dir="/tmp/out", **overrides)  # type: ignore[arg-type]


def test_returns_empty_list_when_image_results_is_empty() -> None:
    client = FakeGeminiClient()

    result = aggregate_series_use_case(make_state(), client)

    assert result == []
    assert client.synthesize_series_calls == []


def test_calls_synthesize_series_once_per_unique_series_id() -> None:
    client = FakeGeminiClient()
    state = make_state(
        series=[
            SeriesInfo("series_1", ["/tmp/a.png"]),
            SeriesInfo("series_2", ["/tmp/b.png"]),
        ],
        image_results=[
            make_image_analysis("/tmp/a.png", "series_1"),
            make_image_analysis("/tmp/b.png", "series_2"),
        ],
    )

    result = aggregate_series_use_case(state, client)

    assert len(result) == 2
    assert len(client.synthesize_series_calls) == 2


def test_groups_multiple_images_from_the_same_series_together() -> None:
    client = FakeGeminiClient()
    paths = ["/tmp/img1.png", "/tmp/img2.png", "/tmp/img3.png"]
    state = make_state(
        series=[SeriesInfo("series_1", paths)],
        image_results=[make_image_analysis(p, "series_1") for p in paths],
    )

    aggregate_series_use_case(state, client)

    assert len(client.synthesize_series_calls) == 1
    _series_id, analyses, _context = client.synthesize_series_calls[0]
    assert len(analyses) == 3


def test_reads_context_file_and_passes_it_to_synthesize_series(context_file: Path) -> None:
    client = FakeGeminiClient()
    state = make_state(
        series=[SeriesInfo("series_1", ["/tmp/a.png"], text_context_path=str(context_file))],
        image_results=[make_image_analysis("/tmp/a.png", "series_1")],
    )

    aggregate_series_use_case(state, client)

    _series_id, _analyses, text_context = client.synthesize_series_calls[0]
    assert text_context == "Patient has COPD. History of smoking."


def test_passes_none_text_context_when_no_context_path() -> None:
    client = FakeGeminiClient()
    state = make_state(
        series=[SeriesInfo("series_1", ["/tmp/a.png"])],
        image_results=[make_image_analysis("/tmp/a.png", "series_1")],
    )

    aggregate_series_use_case(state, client)

    _series_id, _analyses, text_context = client.synthesize_series_calls[0]
    assert text_context is None


def test_proceeds_without_context_when_the_context_file_is_unreadable() -> None:
    client = FakeGeminiClient()
    state = make_state(
        series=[
            SeriesInfo("series_1", ["/tmp/a.png"], text_context_path="/nonexistent/context.txt")
        ],
        image_results=[make_image_analysis("/tmp/a.png", "series_1")],
    )

    result = aggregate_series_use_case(state, client)

    # Graceful degradation: an unreadable note does not fail the series.
    assert len(result) == 1
    _series_id, _analyses, text_context = client.synthesize_series_calls[0]
    assert text_context is None


def test_passes_the_correct_series_id_to_synthesize_series() -> None:
    client = FakeGeminiClient()
    state = make_state(
        series=[SeriesInfo("series_abc", ["/tmp/a.png"])],
        image_results=[make_image_analysis("/tmp/a.png", "series_abc")],
    )

    aggregate_series_use_case(state, client)

    series_id, _analyses, _context = client.synthesize_series_calls[0]
    assert series_id == "series_abc"


def test_returns_summaries_in_order() -> None:
    client = FakeGeminiClient(
        synthesize_series_fn=lambda series_id, _a, _c: make_series_summary(series_id)
    )
    state = make_state(
        series=[SeriesInfo("s1", ["/tmp/a.png"]), SeriesInfo("s2", ["/tmp/b.png"])],
        image_results=[
            make_image_analysis("/tmp/a.png", "s1"),
            make_image_analysis("/tmp/b.png", "s2"),
        ],
    )

    result = aggregate_series_use_case(state, client)

    assert result[0].series_id == "s1"
    assert result[1].series_id == "s2"
