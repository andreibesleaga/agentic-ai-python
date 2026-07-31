"""Port of `tests/unit/application/analyze-evolution.test.ts`."""

from __future__ import annotations

from application.analyze_evolution import analyze_evolution_use_case
from domain.types import GraphState
from fakes import FakeGeminiClient, make_series_summary, make_temporal


def make_state(**overrides: object) -> GraphState:
    return GraphState(input_dir="/tmp/in", output_dir="/tmp/out", **overrides)  # type: ignore[arg-type]


def client_returning(temporal) -> FakeGeminiClient:
    return FakeGeminiClient(analyze_evolution_fn=lambda _summaries, _context: temporal)


def test_calls_analyze_evolution_with_series_results_and_root_context() -> None:
    temporal = make_temporal("Improving", series_count=2, series_ids=["s1", "s2"])
    client = client_returning(temporal)
    summaries = [make_series_summary("s1"), make_series_summary("s2")]

    result = analyze_evolution_use_case(make_state(series_results=summaries), client)

    assert len(client.analyze_evolution_calls) == 1
    assert client.analyze_evolution_calls[0] == (summaries, None)
    assert result is temporal


def test_passes_root_level_text_context_when_provided() -> None:
    temporal = make_temporal("Stable", series_count=2, series_ids=["s1", "s2"])
    client = client_returning(temporal)
    state = make_state(
        series_results=[make_series_summary("s1")],
        root_context_text="Patient has documented COPD since 2020.",
    )

    result = analyze_evolution_use_case(state, client)

    _summaries, root_context = client.analyze_evolution_calls[0]
    assert root_context == "Patient has documented COPD since 2020."
    assert result is temporal


def test_returns_the_temporal_analysis_from_the_client() -> None:
    temporal = make_temporal("Worsening", series_count=2, series_ids=["s1", "s2"])
    client = client_returning(temporal)
    state = make_state(series_results=[make_series_summary("s1"), make_series_summary("s2")])

    result = analyze_evolution_use_case(state, client)

    assert result.progression == "Worsening"
    assert result.series_count == 2


def test_works_with_a_single_series() -> None:
    temporal = make_temporal(
        "SingleSeries",
        series_ids=["s1"],
        forecasted_evolution="Only one series — no temporal comparison available.",
        combined_report="Single series report.",
    )
    client = client_returning(temporal)

    state = make_state(series_results=[make_series_summary("s1")])
    result = analyze_evolution_use_case(state, client)

    assert result.progression == "SingleSeries"


def test_works_with_empty_series_results() -> None:
    temporal = make_temporal(
        "Inconclusive",
        series_count=0,
        series_ids=[],
        forecasted_evolution="No data.",
        combined_report="",
    )
    client = client_returning(temporal)

    result = analyze_evolution_use_case(make_state(series_results=[]), client)

    assert result.series_count == 0
    assert client.analyze_evolution_calls[0] == ([], None)
