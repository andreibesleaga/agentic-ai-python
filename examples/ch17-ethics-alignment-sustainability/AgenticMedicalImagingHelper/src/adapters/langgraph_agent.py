"""LangGraph adapter — port of `src/adapters/langgraph-agent.ts`.

The one place where this port genuinely differs from the TypeScript original.
LangGraph.js expresses fan-out as a `Promise.all` inside a single node with a
`p-limit` cap; LangGraph Python has a first-class primitive for it, so the
fan-out is expressed as the framework intends:

    START ──(conditional edge → list[Send])──▶ analyze_image  ×N   (parallel)
                                                    │
                                                    ▼
                                            aggregate_series       (fan-in)
                                                    │
                                                    ▼
                                            analyze_evolution ──▶ END

Each `Send("analyze_image", task)` starts one branch with its own tiny payload
instead of the whole state. The branches all write to `image_results`, whose
**append reducer is the fan-in**: LangGraph collects the branch writes in task
order — the same order `Promise.all` preserves — and only schedules
`aggregate_series` once every branch has landed.

The state schema stays deliberately minimal: one append reducer, everything
else last-write-wins. The TypeScript `GraphState` also declares `reportPaths`
and `error`, but no node in either version ever writes them (reports are
written after the graph returns), so they are not channels here.
"""

from __future__ import annotations

import operator
from typing import Annotated, TypedDict

from application.aggregate_series import aggregate_series_use_case
from application.analyze_evolution import analyze_evolution_use_case
from application.analyze_image import analyze_image_use_case
from domain.ports import GeminiClient
from domain.types import (
    AnalyzeOptions,
    GraphState,
    ImageAnalysis,
    SeriesInfo,
    SeriesSummary,
    TemporalAnalysis,
)
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send


class MedicalImagingState(TypedDict):
    """The graph's channels. `image_results` is the only one with a reducer —
    `operator.add` on a list is the fan-in accumulator."""

    input_dir: str
    output_dir: str
    series: list[SeriesInfo]
    image_results: Annotated[list[ImageAnalysis], operator.add]
    series_results: list[SeriesSummary]
    evolution_result: TemporalAnalysis | None
    root_context_text: str | None


class ImageTask(TypedDict):
    """The payload of one `Send` — a single image, not the whole state."""

    image_path: str
    series_id: str


def _to_graph_state(state: MedicalImagingState) -> GraphState:
    """Channel state → the domain's :class:`GraphState`, so nothing inside
    `application/` ever sees a LangGraph type."""
    return GraphState(
        input_dir=state["input_dir"],
        output_dir=state["output_dir"],
        series=state["series"],
        image_results=state["image_results"],
        series_results=state["series_results"],
        root_context_text=state["root_context_text"],
    )


def build_medical_imaging_graph(gemini_client: GeminiClient):
    """Compile the three-node graph around an injected client."""

    def fan_out_images(state: MedicalImagingState) -> list[Send | str]:
        """One `Send` per image across every series. With no images at all the
        graph still has to reach the aggregation node, so route straight to it
        rather than terminating early."""
        sends: list[Send | str] = [
            Send("analyze_image", ImageTask(image_path=image_path, series_id=series.series_id))
            for series in state["series"]
            for image_path in series.image_paths
        ]
        return sends or ["aggregate_series"]

    def analyze_image_node(task: ImageTask) -> dict[str, list[ImageAnalysis]]:
        analysis = analyze_image_use_case(task["image_path"], task["series_id"], gemini_client)
        return {"image_results": [analysis]}

    def aggregate_series_node(state: MedicalImagingState) -> dict[str, list[SeriesSummary]]:
        return {"series_results": aggregate_series_use_case(_to_graph_state(state), gemini_client)}

    def analyze_evolution_node(state: MedicalImagingState) -> dict[str, TemporalAnalysis]:
        evolution = analyze_evolution_use_case(_to_graph_state(state), gemini_client)
        return {"evolution_result": evolution}

    graph = StateGraph(MedicalImagingState)
    # `input_schema` says this node is driven by a Send payload, not by the
    # graph state — the one node in the graph with its own input type. Its
    # *return* is still a parent-state update, which LangGraph's overloads
    # cannot express, hence the ignore.
    graph.add_node(
        "analyze_image",
        analyze_image_node,
        input_schema=ImageTask,  # type: ignore[call-overload]
    )
    graph.add_node("aggregate_series", aggregate_series_node)
    graph.add_node("analyze_evolution", analyze_evolution_node)
    graph.add_conditional_edges(START, fan_out_images, ["analyze_image", "aggregate_series"])
    graph.add_edge("analyze_image", "aggregate_series")
    graph.add_edge("aggregate_series", "analyze_evolution")
    graph.add_edge("analyze_evolution", END)
    return graph.compile()


def run_medical_imaging_agent(
    input_dir: str,
    output_dir: str,
    series: list[SeriesInfo],
    gemini_client: GeminiClient,
    options: AnalyzeOptions,
    root_context_text: str | None = None,
) -> GraphState:
    """Run the full pipeline and return the final state.

    `options.concurrency` becomes LangGraph's `max_concurrency`, which caps how
    many `Send` branches run at once — the role `p-limit` plays in the
    TypeScript version.
    """
    app = build_medical_imaging_graph(gemini_client)

    initial: MedicalImagingState = {
        "input_dir": input_dir,
        "output_dir": output_dir,
        "series": series,
        "image_results": [],
        "series_results": [],
        "evolution_result": None,
        "root_context_text": root_context_text,
    }

    final = app.invoke(initial, config={"max_concurrency": max(1, options.concurrency)})

    return GraphState(
        input_dir=final["input_dir"],
        output_dir=final["output_dir"],
        series=final["series"],
        image_results=final["image_results"],
        series_results=final["series_results"],
        evolution_result=final["evolution_result"],
        root_context_text=final["root_context_text"],
    )
