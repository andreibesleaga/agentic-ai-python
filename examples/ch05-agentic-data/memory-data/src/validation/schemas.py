"""The dual-validator boundary (ch05 §5.3).

The TypeScript original runs *two* validation libraries on purpose — zod at
the LLM boundary and valibot on the telemetry firehose — because the two
boundaries have genuinely different economics. This port keeps the duality
but changes what sits in each lane:

  Lane A — **pydantic** for the LLM boundary (`ResearchBrief`). One schema
  object does double duty: it compiles to the JSON Schema that OpenAI's
  structured-output mode uses to *constrain* the model, and it validates the
  response that comes back. That is exactly zod's role in the original.

  Lane B — **a hand-rolled validator** for telemetry (`check_telemetry_event`).
  Valibot's pitch is "<1 KB, no object graph, cheap enough for thousands of
  events per second". In Python the honest analogue of that pitch is *no
  validation library at all*: ~30 lines of `isinstance` checks, no model
  construction, no error-object allocation on the happy path.

Lane B still needs to be trustworthy, so the pydantic mirror of the telemetry
schema (`AgentTelemetryEventSchema`) is kept alongside it and
`tests/test_validation.py` asserts the two lanes accept and reject exactly the
same events. That parity test is what makes the cheap lane safe to use.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

# ---------------------------------------------------------
# 1. pydantic: LLM tool schema at the agent boundary
#    Adapted from DatabaseQueryToolSchema in ch05 §5.3.
#    Field descriptions compile into JSON Schema hints that
#    guide the model toward valid outputs.
# ---------------------------------------------------------

Category = Literal["technology", "science", "business", "other"]


class ResearchBrief(BaseModel):
    """A structured research brief produced by the research agent."""

    # Strict, like zod: a model that answers `"0.92"` for a number field has
    # made a mistake worth surfacing, not one worth silently coercing away.
    # Frozen because a validated brief is a value, not a scratchpad — which is
    # also what lets the canned offline briefs be shared safely.
    model_config = ConfigDict(strict=True, frozen=True)

    topic: str = Field(min_length=1, description="The research topic that was investigated.")
    summary: str = Field(
        min_length=10,
        description="A concise 2-3 sentence summary of key findings.",
    )
    key_points: list[str] = Field(
        min_length=1,
        max_length=5,
        description="Bullet-point list of the most important findings, 1-5 items.",
    )
    category: Category = Field(description="The primary domain category of this research.")
    confidence_score: float = Field(
        ge=0,
        le=1,
        description="Model confidence in the accuracy of this brief, 0.0-1.0.",
    )
    related_topics: list[str] = Field(
        default_factory=list,
        max_length=3,
        description="Up to 3 related topics worth investigating next.",
    )


def validate_research_brief(raw_output: object) -> ResearchBrief:
    """Validate raw LLM output, formatting failures so the model can
    self-correct on the next turn (the ch05 §5.3 pattern)."""
    try:
        return ResearchBrief.model_validate(raw_output)
    except ValidationError as err:
        details = " | ".join(
            f"{'.'.join(str(p) for p in issue['loc'])}: {issue['msg']}" for issue in err.errors()
        )
        raise ValueError(f"LLM output validation failed: {details}") from err


# ---------------------------------------------------------
# 2. Hand-rolled validator: high-throughput internal telemetry
#    Mirrors AgentTelemetryEventSchema from ch05 §5.3, where the
#    original reaches for valibot. Here the "small, fast, no
#    library" lane is written out longhand so the cost of the
#    check is visible on the page.
# ---------------------------------------------------------

EventType = Literal["TASK_STARTED", "TOOL_INVOKED", "TASK_COMPLETED", "TASK_FAILED"]
EVENT_TYPES: tuple[str, ...] = get_args(EventType)

# Same shape valibot's `v.uuid()` accepts: 8-4-4-4-12 hex, case-insensitive.
# Kept as a plain string (no `re.I` flag) so the pydantic mirror below can
# reuse the exact same pattern and the two lanes cannot drift apart.
UUID_PATTERN = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
UUID_RE = re.compile(UUID_PATTERN)

METRIC_FIELDS = ("cpu_usage_percent", "memory_consumed_kb", "tokens_generated", "latency_ms")


@dataclass(frozen=True)
class AgentMetrics:
    cpu_usage_percent: float
    memory_consumed_kb: float
    tokens_generated: float
    latency_ms: float


@dataclass(frozen=True)
class AgentTelemetryEvent:
    event_id: str
    agent_id: str
    workflow_id: str
    timestamp: float
    event_type: str
    metrics: AgentMetrics


def _is_number(value: object) -> bool:
    # bool is a subclass of int in Python; a telemetry counter of `True` is a bug.
    return isinstance(value, int | float) and not isinstance(value, bool)


def _is_text(value: object) -> bool:
    return isinstance(value, str)


def _is_uuid(value: object) -> bool:
    return isinstance(value, str) and UUID_RE.match(value) is not None


def _is_event_type(value: object) -> bool:
    return value in EVENT_TYPES


# (field, predicate, message). A table beats an if-ladder here: the whole
# contract is readable at a glance, adding a field is one line, and the cost
# per event stays one predicate call per field.
Check = tuple[str, Callable[[object], bool], str]

EVENT_CHECKS: tuple[Check, ...] = (
    ("event_id", _is_uuid, "expected a UUID string"),
    ("agent_id", _is_text, "expected a string"),
    ("workflow_id", _is_text, "expected a string"),
    ("timestamp", _is_number, "expected a number"),
    ("event_type", _is_event_type, f"expected one of {', '.join(EVENT_TYPES)}"),
)

METRIC_CHECKS: tuple[Check, ...] = tuple(
    (name, _is_number, "expected a number") for name in METRIC_FIELDS
)


def check_telemetry_event(raw: object) -> list[str]:
    """The cheap lane: returns a list of field errors, empty when the event is
    valid. No model construction, no exception on the happy path."""
    if not isinstance(raw, dict):
        return ["(root): expected an object"]

    errors = [f"{name}: {msg}" for name, ok, msg in EVENT_CHECKS if not ok(raw.get(name))]

    metrics = raw.get("metrics")
    if not isinstance(metrics, dict):
        errors.append("metrics: expected an object")
        return errors

    errors.extend(
        f"metrics.{name}: {msg}" for name, ok, msg in METRIC_CHECKS if not ok(metrics.get(name))
    )
    return errors


class AgentMetricsSchema(BaseModel):
    model_config = ConfigDict(strict=True)

    cpu_usage_percent: float
    memory_consumed_kb: float
    tokens_generated: float
    latency_ms: float


class AgentTelemetryEventSchema(BaseModel):
    """The pydantic mirror of the hand-rolled telemetry validator. Not used on
    the hot path — it exists so `tests/test_validation.py` can prove the two
    lanes agree, and so the schema is available for tooling/docs."""

    # Strict, so the two lanes reject the same inputs: the hand-rolled lane
    # does `isinstance` checks and coerces nothing, and neither does this one.
    model_config = ConfigDict(strict=True)

    event_id: Annotated[str, StringConstraints(pattern=UUID_PATTERN)]
    agent_id: str
    workflow_id: str
    timestamp: float
    event_type: EventType
    metrics: AgentMetricsSchema


def ingest_telemetry_event(raw: object) -> AgentTelemetryEvent:
    """The production telemetry path: validate with the cheap lane, then build
    the plain dataclass. In production, failed events are routed to a DLQ
    rather than killing the telemetry pipeline (ch05 §5.3 pattern)."""
    errors = check_telemetry_event(raw)
    if errors:
        print(f"[Telemetry DLQ] Dropped malformed event: {'; '.join(errors)}")
        raise ValueError("Telemetry validation failure — event routed to DLQ.")

    event: dict[str, Any] = raw  # type: ignore[assignment]  # check_telemetry_event proved the shape
    metrics: dict[str, Any] = event["metrics"]
    return AgentTelemetryEvent(
        event_id=event["event_id"],
        agent_id=event["agent_id"],
        workflow_id=event["workflow_id"],
        timestamp=float(event["timestamp"]),
        event_type=event["event_type"],
        metrics=AgentMetrics(*(float(metrics[name]) for name in METRIC_FIELDS)),
    )
