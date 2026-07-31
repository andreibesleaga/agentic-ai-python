"""Temporal use case — port of `src/application/analyze-evolution.use-case.ts`.

Compares every series summary in the state, passing along the optional
root-level context file (the patient-level notes that sit beside the series
folders rather than inside one).
"""

from __future__ import annotations

from domain.ports import GeminiClient
from domain.types import GraphState, TemporalAnalysis


def analyze_evolution_use_case(
    state: GraphState, gemini_client: GeminiClient
) -> TemporalAnalysis:
    """Analyze progression across all series summaries collected so far."""
    return gemini_client.analyze_evolution(state.series_results, state.root_context_text)
