"""Gemini vision client — port of `src/infrastructure/gemini-client.ts`.

Two seams live here, one inside the other:

1. :class:`VisionModel` — the *transport* seam, one method wide. Either
   :class:`GeminiVisionModel` (a real `google-genai` call with Google Search
   grounding) or :class:`OfflineVisionModel` (deterministic canned text). This
   is where the repo-wide offline-fallback invariant is implemented: no key →
   canned; key present but the call raises → the *same* canned text, never a
   crash and never a leaked provider error.
2. :class:`GeminiClient` — the *use-case* seam, three methods wide, which the
   `application` layer depends on and the end-to-end tests replace with a
   fake. :class:`GeminiAnalysisClient` turns a :class:`VisionModel` into it.

The canned offline text is written to be obviously non-clinical: it states, in
every section, that no model was called and that nothing was read from the
image. An offline run must never look like a diagnosis.
"""

from __future__ import annotations

import io
import os
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol, TypeVar

from domain.types import (
    DISCLAIMER,
    MAX_CONTEXT_LENGTH,
    ImageAnalysis,
    ProgressionStatus,
    SeriesSummary,
    TemporalAnalysis,
)

DEFAULT_GEMINI_MODEL = "gemini-2.5-pro"

#: Images are downscaled to fit this box before submission — a cost, latency
#: and payload-size control (ADR-003 in the TypeScript original).
MAX_IMAGE_EDGE = 1024

#: An ISO-8601 timestamp provider. Injected so no output in this project
#: depends on the wall clock at assertion time.
Clock = Callable[[], str]

T = TypeVar("T")


# ─── Timeout guard ────────────────────────────────────────────────────────────

DEFAULT_GEMINI_TIMEOUT_MS = 120_000


def _timeout_ms_from_env(raw: str | None) -> int:
    """A positive integer from the environment, else the default (never raises)."""
    try:
        value = int(raw or "")
    except ValueError:
        return DEFAULT_GEMINI_TIMEOUT_MS
    return value if value > 0 else DEFAULT_GEMINI_TIMEOUT_MS


#: Per-request Gemini timeout (ms). Overridable via GEMINI_TIMEOUT_MS.
GEMINI_TIMEOUT_MS = _timeout_ms_from_env(os.environ.get("GEMINI_TIMEOUT_MS"))


def with_timeout(op: Callable[[], T], ms: int, label: str) -> T:
    """Run a blocking Gemini call against a wall-clock deadline, so a hung or
    slow request can never stall the pipeline indefinitely. The sync form of the
    TypeScript `withTimeout` (`Promise.race` against a timer): the call runs on
    one worker thread and the caller stops waiting after `ms`. The SDK request
    also carries `HttpOptions(timeout=...)` (see :class:`GeminiVisionModel`),
    which cancels it at the network level, so an abandoned call ends too."""
    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(op)
    try:
        return future.result(timeout=ms / 1000)
    except FutureTimeout:
        raise TimeoutError(f"{label} timed out after {ms}ms") from None
    finally:
        pool.shutdown(wait=False)


def utc_now_iso() -> str:
    """`2026-07-31T09:15:04.123Z` — the same shape as JavaScript's
    `new Date().toISOString()`, so report timestamps match the TypeScript
    original's format."""
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


# ─── Prompt templates ─────────────────────────────────────────────────────────

IMAGE_ANALYSIS_PROMPT = f"""You are a highly skilled medical imaging expert with extensive \
knowledge in radiology and diagnostic imaging. Analyze the patient's medical image and structure \
your response as follows:

### 1. Image Type & Region
- Specify imaging modality (X-ray/MRI/CT/Ultrasound/etc.)
- Identify the patient's anatomical region and positioning
- Comment on image quality and technical adequacy

### 2. Key Findings
- List primary observations systematically
- Note any abnormalities with precise descriptions
- Include measurements and densities where relevant
- Describe location, size, shape, and characteristics
- Rate severity: Normal/Mild/Moderate/Severe

### 3. Diagnostic Assessment
- Provide primary diagnosis with confidence level
- List differential diagnoses in order of likelihood
- Support each diagnosis with observed evidence
- Note any critical or urgent findings

### 4. Patient-Friendly Explanation
- Explain the findings in simple, clear language
- Avoid medical jargon or provide clear definitions
- Include visual analogies if helpful
- Address common patient concerns related to these findings

### 5. Research Context
Use Google Search to find:
- Recent medical literature about similar findings
- Standard treatment protocols
- Relevant medical links (2-3 key references)

Format your response using clear markdown headers and bullet points. Be concise yet thorough.

{DISCLAIMER}"""

#: A literal lifted out of :func:`build_evolution_prompt` so the offline model
#: can tell an evolution prompt from a series-synthesis one without either side
#: growing a mode flag.
EVOLUTION_PROMPT_MARKER = "analyzing disease progression across"


def build_series_prompt(
    series_id: str, image_count: int, analyses_text: str, text_context: str | None = None
) -> str:
    context_section = ""
    if text_context:
        context_section = f"\n<context>\n{text_context[:MAX_CONTEXT_LENGTH]}\n</context>\n"

    return f"""You are a medical imaging specialist synthesizing findings from {image_count} \
images of the same series ({series_id}).

Individual image analyses:
{analyses_text}
{context_section}
Provide:
1. Consistent findings across all images
2. Discrepancies between views (and possible explanations)
3. Primary diagnosis with confidence level (High/Medium/Low)
4. Differential diagnoses in order of likelihood
5. Series-level clinical summary

Use clear markdown headers and bullet points.

{DISCLAIMER}"""


def build_evolution_prompt(
    series_count: int, summaries_text: str, root_context: str | None = None
) -> str:
    context_section = ""
    if root_context:
        context_section = (
            f'\n<context source="user-provided context">\n'
            f"{root_context[:MAX_CONTEXT_LENGTH]}\n</context>\n"
        )

    return f"""You are a medical imaging specialist {EVOLUTION_PROMPT_MARKER} {series_count} \
imaging sessions (ordered chronologically by series name).

Series summaries:
{summaries_text}
{context_section}
Analyze:
1. Changes between sessions (improving / stable / worsening per finding)
2. Overall progression trend (Improving/Stable/Worsening/Inconclusive)
3. Key inflection points
4. Forecasted evolution without treatment
5. Treatment recommendations based on observed trends

Use clear markdown headers and bullet points.

{DISCLAIMER}"""


# ─── The transport seam ───────────────────────────────────────────────────────


@dataclass
class ImagePart:
    """An image ready for submission: raw bytes plus their MIME type. The
    TypeScript client's `inlineData` part, before base64 encoding — the
    `google-genai` SDK does that encoding itself."""

    data: bytes
    mime_type: str


class VisionModel(Protocol):
    """One call, one string back. Narrow on purpose: everything above this line
    is testable without a network."""

    @property
    def live(self) -> bool:
        """True = talking to a real provider; False = deterministic offline."""
        ...

    def generate(self, prompt: str, image: ImagePart | None = None) -> str: ...


# The canned offline responses. They deliberately keep the section headings the
# parsers look for while asserting, in every section, that nothing was read
# from the image — an offline run must be unmistakable, not plausible.

OFFLINE_IMAGE_RESPONSE = f"""### 1. Image Type & Region
- Modality: not determined offline
- Region: not determined offline
- Image quality: not assessed offline

### 2. Key Findings
- OFFLINE MODE — no vision model was called, so nothing here was read from the image.
- This canned placeholder exists so the pipeline, the report shapes and the disclaimers can be \
inspected without an API key.
- Set GOOGLE_API_KEY (or GEMINI_API_KEY) to obtain a real analysis.

### 3. Diagnostic Assessment
- Primary: not assessed offline (no model was called)
- Differential: none — no assessment was performed
- Confidence: none — a placeholder is not a measurement, and carries no uncertainty estimate

### 4. Patient-Friendly Explanation
Nothing in this report describes your image. The tool ran with no AI model connected and filled \
the report in with fixed text. It contains no findings, no diagnosis and no measurement.

### 5. Research Context
Literature grounding is a live-mode feature; no sources were retrieved offline.

{DISCLAIMER}"""

OFFLINE_SERIES_RESPONSE = f"""## Series Synthesis (offline placeholder)

- Primary: not assessed offline (no model was called)
- Consistent findings across images: none extracted — no model was called
- Discrepancies between views: none extracted — no model was called
- Confidence level: none — a placeholder is not a measurement, and carries no uncertainty estimate

No part of this synthesis was derived from the submitted images.
Set GOOGLE_API_KEY (or GEMINI_API_KEY) to run the real synthesis.

{DISCLAIMER}"""

OFFLINE_EVOLUTION_RESPONSE = f"""## Temporal Evolution (offline placeholder)

- Progression: not determined — no model was called
- Changes between sessions: none extracted offline
- Forecast: none — no forecast can be made without a model
- Treatment recommendations: none — clinical recommendations require a qualified professional

Set GOOGLE_API_KEY (or GEMINI_API_KEY) to run the real temporal comparison.

{DISCLAIMER}"""


class OfflineVisionModel:
    """The keyless path: deterministic canned text, zero network, zero cost."""

    live = False

    def generate(self, prompt: str, image: ImagePart | None = None) -> str:
        if image is not None:
            return OFFLINE_IMAGE_RESPONSE
        if EVOLUTION_PROMPT_MARKER in prompt:
            return OFFLINE_EVOLUTION_RESPONSE
        return OFFLINE_SERIES_RESPONSE


class GeminiVisionModel:
    """The live path: `google-genai` with Google Search grounding enabled, so
    section 5 of the analysis prompt can cite real literature (ADR-002).

    A plain transport — it does not catch anything. Degradation is
    :class:`FallbackVisionModel`'s single job, one layer out.
    """

    live = True

    def __init__(
        self,
        api_key: str,
        model_name: str = DEFAULT_GEMINI_MODEL,
        timeout_ms: int = GEMINI_TIMEOUT_MS,
    ) -> None:
        from google import genai
        from google.genai import types

        self._client = genai.Client(api_key=api_key)
        self._model_name = model_name
        self._timeout_ms = timeout_ms
        self._config = types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
            http_options=types.HttpOptions(timeout=timeout_ms),
        )
        self._part_from_bytes = types.Part.from_bytes

    def generate(self, prompt: str, image: ImagePart | None = None) -> str:
        contents: list[Any] = []
        if image is not None:
            contents.append(self._part_from_bytes(data=image.data, mime_type=image.mime_type))
        contents.append(prompt)
        response = with_timeout(
            lambda: self._client.models.generate_content(
                model=self._model_name, contents=contents, config=self._config
            ),
            self._timeout_ms,
            "Gemini request",
        )
        return response.text or ""


class FallbackVisionModel:
    """The offline-fallback invariant, expressed once as an object: whatever
    `primary` raises, the caller gets `fallback`'s deterministic text instead.

    A provider outage must not become a second, untyped failure mode on top of
    the ``status="error"`` one the pipeline already models — and the provider's
    error string must never reach a report a clinician might read.
    """

    def __init__(self, primary: VisionModel, fallback: VisionModel | None = None) -> None:
        self._primary = primary
        self._fallback: VisionModel = fallback or OfflineVisionModel()

    @property
    def live(self) -> bool:
        return self._primary.live

    def generate(self, prompt: str, image: ImagePart | None = None) -> str:
        try:
            return self._primary.generate(prompt, image)
        except Exception:  # noqa: BLE001 - degrade on anything: that is the invariant
            return self._fallback.generate(prompt, image)


def make_vision_model(api_key: str | None, model_name: str = DEFAULT_GEMINI_MODEL) -> VisionModel:
    """The one line that decides live or offline. Called once, at the entry
    point; the rest of the program only ever sees a :class:`VisionModel`."""
    if api_key:
        return FallbackVisionModel(GeminiVisionModel(api_key, model_name))
    return OfflineVisionModel()


# ─── Image preparation ────────────────────────────────────────────────────────


def prepare_image_for_gemini(image_path: str) -> ImagePart:
    """Downscale to fit inside a 1024×1024 box (never enlarging) and re-encode
    as PNG. Pillow's `thumbnail` is the equivalent of sharp's
    `fit: "inside", withoutEnlargement: true`."""
    from PIL import Image

    with Image.open(image_path) as image:
        image.load()
        prepared = image.copy()

    prepared.thumbnail((MAX_IMAGE_EDGE, MAX_IMAGE_EDGE))
    buffer = io.BytesIO()
    prepared.save(buffer, format="PNG")
    return ImagePart(data=buffer.getvalue(), mime_type="image/png")


# ─── The use-case seam (the `GeminiClient` port lives in `domain/ports.py`) ───


class GeminiAnalysisClient:
    """Port of `createGeminiClient`: the three :class:`GeminiClient`
    operations over one :class:`VisionModel`, none of which ever raises."""

    def __init__(self, model: VisionModel, now: Clock = utc_now_iso) -> None:
        self._model = model
        self._now = now

    # ── per image ─────────────────────────────────────────────────────────
    def analyze_image(self, image_path: str, series_id: str) -> ImageAnalysis:
        processed_at = self._now()
        try:
            image = prepare_image_for_gemini(image_path)
            raw_response = self._model.generate(IMAGE_ANALYSIS_PROMPT, image)
        except Exception as exc:  # noqa: BLE001 - a bad file fails one image, not the batch
            return ImageAnalysis(
                image_path=image_path,
                series_id=series_id,
                status="error",
                processed_at=processed_at,
                error_message=str(exc),
            )

        return ImageAnalysis(
            image_path=image_path,
            series_id=series_id,
            status="success",
            processed_at=processed_at,
            modality=extract_modality(raw_response),
            findings=extract_findings(raw_response),
            summary=extract_summary(raw_response),
            raw_response=raw_response,
        )

    # ── per series ────────────────────────────────────────────────────────
    def synthesize_series(
        self, series_id: str, analyses: list[ImageAnalysis], text_context: str | None
    ) -> SeriesSummary:
        processed_at = self._now()
        successful = [a for a in analyses if a.status == "success"]
        analyses_text = "\n\n---\n\n".join(
            f"**Image {i + 1}** ({a.image_path}):\n{a.raw_response or ''}"
            for i, a in enumerate(successful)
        )
        prompt = build_series_prompt(series_id, len(analyses), analyses_text, text_context)

        try:
            report = self._model.generate(prompt)
        except Exception as exc:  # noqa: BLE001 - a failed synthesis is still a reviewable report
            report = f"Series synthesis failed: {exc}"

        return SeriesSummary(
            series_id=series_id,
            image_count=len(analyses),
            success_count=len(successful),
            failure_count=len(analyses) - len(successful),
            consistent_findings=[],
            discrepancies=[],
            primary_diagnosis=extract_diagnosis(report),
            differential_diagnoses=[],
            confidence_level="Medium",
            text_context_used=bool(text_context),
            report=report,
            processed_at=processed_at,
        )

    # ── across series ─────────────────────────────────────────────────────
    def analyze_evolution(
        self, summaries: list[SeriesSummary], root_context: str | None
    ) -> TemporalAnalysis:
        processed_at = self._now()
        series_ids = [s.series_id for s in summaries]

        if len(summaries) == 1:
            return TemporalAnalysis(
                series_count=1,
                series_ids=series_ids,
                progression="SingleSeries",
                trends=[],
                forecasted_evolution=(
                    "Only one series available — temporal analysis requires multiple sessions."
                ),
                treatment_recommendations=[],
                combined_report=summaries[0].report,
                processed_at=processed_at,
            )

        summaries_text = "\n\n---\n\n".join(
            f"**Series {i + 1}: {s.series_id}**\n{s.report}" for i, s in enumerate(summaries)
        )
        prompt = build_evolution_prompt(len(summaries), summaries_text, root_context)

        try:
            combined_report = self._model.generate(prompt)
        except Exception as exc:  # noqa: BLE001 - see synthesize_series
            combined_report = f"Evolution analysis failed: {exc}"

        return TemporalAnalysis(
            series_count=len(summaries),
            series_ids=series_ids,
            progression=extract_progression(combined_report),
            trends=[],
            forecasted_evolution="",
            treatment_recommendations=[],
            combined_report=combined_report,
            processed_at=processed_at,
        )


# ─── Response parsers (lightweight extraction) ────────────────────────────────

_MODALITY_RE = re.compile(
    r"modality[:\s]+(X-ray|MRI|CT|Ultrasound|PET|Nuclear Medicine)", re.IGNORECASE
)
_FINDINGS_RE = re.compile(
    r"### 2\. Key Findings\n(.*?)(?=###|\Z)", re.IGNORECASE | re.DOTALL
)
_SUMMARY_RE = re.compile(
    r"### 4\. Patient-Friendly Explanation\n(.*?)(?=###|\Z)", re.IGNORECASE | re.DOTALL
)
_DIAGNOSIS_RE = re.compile(r"Primary[:\s]+([^\n]+)", re.IGNORECASE)


def extract_modality(text: str) -> str | None:
    match = _MODALITY_RE.search(text)
    return match.group(1) if match else None


def extract_findings(text: str) -> list[str]:
    """Bullet lines out of the "Key Findings" section, dashes stripped."""
    match = _FINDINGS_RE.search(text)
    if not match:
        return []
    findings: list[str] = []
    for raw_line in match.group(1).split("\n"):
        line = raw_line.strip()
        if not line.startswith("-"):
            continue
        finding = line.removeprefix("-").strip()
        if finding:
            findings.append(finding)
    return findings


def extract_summary(text: str) -> str | None:
    match = _SUMMARY_RE.search(text)
    return match.group(1).strip() if match else None


def extract_diagnosis(text: str) -> str:
    match = _DIAGNOSIS_RE.search(text)
    return match.group(1).strip() if match else "See full report"


def extract_progression(text: str) -> ProgressionStatus:
    lowered = text.lower()
    if "improving" in lowered:
        return "Improving"
    if "worsening" in lowered:
        return "Worsening"
    if "stable" in lowered:
        return "Stable"
    return "Inconclusive"
