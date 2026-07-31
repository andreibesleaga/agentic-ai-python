"""Port of `tests/unit/adapters/langgraph-agent.test.ts`, plus the cases the
Python fan-out earns: `Send` ordering, the concurrency cap, and the
zero-image route.

The graph is driven with a :class:`FakeGeminiClient`, so these tests prove the
topology and the reducers — never a model.
"""

from __future__ import annotations

from adapters.langgraph_agent import run_medical_imaging_agent
from domain.types import AnalyzeOptions, SeriesInfo
from fakes import FakeGeminiClient, make_image_analysis, make_series_summary, make_temporal

OPTIONS = AnalyzeOptions(concurrency=2, verbose=False)


def run(series: list[SeriesInfo], client: FakeGeminiClient, **kwargs: object):
    return run_medical_imaging_agent(
        "/tmp/in", "/tmp/out", series, client, OPTIONS, **kwargs  # type: ignore[arg-type]
    )


def test_returns_a_state_with_evolution_result_populated() -> None:
    client = FakeGeminiClient()

    state = run([SeriesInfo("s1", ["/tmp/in/s1/img.png"])], client)

    assert state.evolution_result is not None
    assert state.evolution_result.progression == "SingleSeries"


def test_calls_analyze_image_for_each_image_path() -> None:
    client = FakeGeminiClient()
    paths = ["/tmp/in/s1/img1.png", "/tmp/in/s1/img2.png"]

    run([SeriesInfo("s1", paths)], client)

    assert len(client.analyze_image_calls) == 2
    assert (paths[0], "s1") in client.analyze_image_calls
    assert (paths[1], "s1") in client.analyze_image_calls


def test_calls_synthesize_series_once_per_series() -> None:
    client = FakeGeminiClient()

    run(
        [
            SeriesInfo("s1", ["/tmp/in/s1/img.png"]),
            SeriesInfo("s2", ["/tmp/in/s2/img.png"]),
        ],
        client,
    )

    assert len(client.synthesize_series_calls) == 2


def test_calls_analyze_evolution_once_with_all_series_summaries() -> None:
    client = FakeGeminiClient()

    run([SeriesInfo("s1", ["/tmp/in/s1/img.png"])], client)

    assert len(client.analyze_evolution_calls) == 1


def test_populates_image_results_in_the_returned_state() -> None:
    client = FakeGeminiClient()

    state = run([SeriesInfo("s1", ["/tmp/in/s1/img.png"])], client)

    assert len(state.image_results) == 1
    assert state.image_results[0].series_id == "s1"


def test_populates_series_results_in_the_returned_state() -> None:
    client = FakeGeminiClient(
        synthesize_series_fn=lambda series_id, _a, _c: make_series_summary(series_id)
    )

    state = run([SeriesInfo("s1", ["/tmp/in/s1/img.png"])], client)

    assert len(state.series_results) == 1
    assert state.series_results[0].series_id == "s1"


def test_fan_in_preserves_send_order() -> None:
    """The append reducer collects branch writes in task order, which is what
    `Promise.all` gives the TypeScript version for free. Report ordering — and
    therefore every golden assertion downstream — depends on this."""
    client = FakeGeminiClient()
    paths = [f"/tmp/in/s1/img{i}.png" for i in range(1, 7)]

    state = run([SeriesInfo("s1", paths)], client)

    assert [r.image_path for r in state.image_results] == paths


def test_fan_out_spans_every_series() -> None:
    client = FakeGeminiClient()

    state = run(
        [
            SeriesInfo("s1", ["/tmp/in/s1/a.png", "/tmp/in/s1/b.png"]),
            SeriesInfo("s2", ["/tmp/in/s2/c.png"]),
        ],
        client,
    )

    assert [r.series_id for r in state.image_results] == ["s1", "s1", "s2"]


def test_a_concurrency_of_one_still_analyses_every_image() -> None:
    client = FakeGeminiClient()
    paths = ["/tmp/in/s1/a.png", "/tmp/in/s1/b.png", "/tmp/in/s1/c.png"]

    state = run_medical_imaging_agent(
        "/tmp/in", "/tmp/out", [SeriesInfo("s1", paths)], client, AnalyzeOptions(concurrency=1)
    )

    assert [r.image_path for r in state.image_results] == paths


def test_no_images_still_reaches_aggregation_and_evolution() -> None:
    """An empty `Send` list would terminate the graph, so the fan-out routes
    straight to `aggregate_series` instead."""
    client = FakeGeminiClient(
        analyze_evolution_fn=lambda summaries, _c: make_temporal(
            "Inconclusive", series_count=len(summaries), series_ids=[]
        )
    )

    state = run([], client)

    assert state.image_results == []
    assert state.series_results == []
    assert len(client.analyze_evolution_calls) == 1
    assert state.evolution_result is not None


def test_one_failing_image_does_not_stop_the_others() -> None:
    def analyze(image_path: str, series_id: str):
        if image_path.endswith("bad.png"):
            return make_image_analysis(image_path, series_id, status="error")
        return make_image_analysis(image_path, series_id)

    client = FakeGeminiClient(analyze_image_fn=analyze)
    paths = ["/tmp/in/s1/good.png", "/tmp/in/s1/bad.png", "/tmp/in/s1/other.png"]

    state = run([SeriesInfo("s1", paths)], client)

    assert [r.status for r in state.image_results] == ["success", "error", "success"]


def test_root_context_reaches_the_evolution_step() -> None:
    client = FakeGeminiClient()

    run([SeriesInfo("s1", ["/tmp/in/s1/img.png"])], client, root_context_text="Patient notes")

    _summaries, root_context = client.analyze_evolution_calls[0]
    assert root_context == "Patient notes"
