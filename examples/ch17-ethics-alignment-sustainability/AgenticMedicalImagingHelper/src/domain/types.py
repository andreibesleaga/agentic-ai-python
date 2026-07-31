"""Domain entities and constants — port of the TypeScript `src/domain/types.ts`.

The teaching point of Chapter 17 lives in one line of this file: every output
type carries a mandatory ``disclaimer`` field, and its default is the
project-wide :data:`DISCLAIMER`. The TypeScript original enforces that at the
type level (the field is non-optional); here the dataclass default makes it
structurally impossible to construct an :class:`ImageAnalysis`,
:class:`SeriesSummary` or :class:`TemporalAnalysis` without one.

Pure data. No I/O, no clock, no environment — timestamps arrive as strings
from an injected clock at the infrastructure boundary.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

# ─── Constants ────────────────────────────────────────────────────────────────

#: Verbatim from the TypeScript original. Printed on every report, embedded in
#: every prompt, and asserted by the "walk the output tree" tests. Do not
#: shorten, soften or reword it.
DISCLAIMER = (
    "⚠️ DISCLAIMER: This analysis is AI-generated for educational and informational purposes only. "
    "It is NOT a substitute for professional medical diagnosis or treatment. "
    "All findings must be reviewed by a qualified healthcare professional before any clinical "
    "decision is made."
)

SUPPORTED_IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg"})

#: Context files are truncated before they reach a prompt — a prompt-injection
#: and cost control, not a formatting choice.
MAX_CONTEXT_LENGTH = 2000

# ─── Input ────────────────────────────────────────────────────────────────────


@dataclass
class SeriesInfo:
    """A discovered series folder with its images and optional context file."""

    series_id: str
    image_paths: list[str]
    text_context_path: str | None = None


# ─── Per-image analysis ───────────────────────────────────────────────────────

ImageQuality = Literal["Poor", "Fair", "Good", "Excellent"]
Severity = Literal["Normal", "Mild", "Moderate", "Severe"]
AnalysisStatus = Literal["success", "error"]


@dataclass
class Abnormality:
    name: str
    severity: Severity
    confidence: float
    description: str


@dataclass
class ImageAnalysis:
    image_path: str
    series_id: str
    status: AnalysisStatus
    processed_at: str
    error_message: str | None = None
    modality: str | None = None
    anatomy_region: str | None = None
    quality: ImageQuality | None = None
    findings: list[str] | None = None
    abnormalities: list[Abnormality] | None = None
    summary: str | None = None
    raw_response: str | None = None
    disclaimer: str = DISCLAIMER


# ─── Per-series aggregation ───────────────────────────────────────────────────


@dataclass
class SeriesSummary:
    series_id: str
    image_count: int
    success_count: int
    failure_count: int
    consistent_findings: list[str]
    discrepancies: list[str]
    primary_diagnosis: str
    differential_diagnoses: list[str]
    confidence_level: str
    text_context_used: bool
    report: str
    processed_at: str
    text_context_path: str | None = None
    disclaimer: str = DISCLAIMER


# ─── Temporal evolution ───────────────────────────────────────────────────────

ProgressionStatus = Literal[
    "Improving", "Stable", "Worsening", "Inconclusive", "SingleSeries"
]
TrendDirection = Literal["Improving", "Stable", "Worsening"]


@dataclass
class TrendItem:
    finding: str
    trend: TrendDirection
    details: str


@dataclass
class TemporalAnalysis:
    series_count: int
    series_ids: list[str]
    progression: ProgressionStatus
    trends: list[TrendItem]
    forecasted_evolution: str
    treatment_recommendations: list[str]
    combined_report: str
    processed_at: str
    disclaimer: str = DISCLAIMER


# ─── Pipeline state ───────────────────────────────────────────────────────────


@dataclass
class GraphState:
    """The pipeline's accumulated state. The LangGraph adapter converts its own
    `TypedDict` channel state into this on the way into a use case, so nothing
    inside `application/` ever imports LangGraph."""

    input_dir: str
    output_dir: str
    series: list[SeriesInfo] = field(default_factory=list)
    image_results: list[ImageAnalysis] = field(default_factory=list)
    series_results: list[SeriesSummary] = field(default_factory=list)
    evolution_result: TemporalAnalysis | None = None
    report_paths: list[str] | None = None
    error: str | None = None
    root_context_text: str | None = None


# ─── CLI options ──────────────────────────────────────────────────────────────


@dataclass
class AnalyzeOptions:
    concurrency: int = 5
    verbose: bool = False
    series: list[str] | None = None
