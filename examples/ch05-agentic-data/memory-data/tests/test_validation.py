"""Port of the TypeScript `tests/validation.test.ts`, case for case.

The TS suite exercises two validation libraries (zod at the LLM boundary,
valibot on the telemetry firehose); this suite exercises the two lanes this
port uses instead — pydantic and a hand-rolled validator — and adds the
parity block that proves the cheap lane accepts and rejects exactly what the
pydantic mirror does.
"""

from __future__ import annotations

import pytest
from validation.schemas import (
    EVENT_TYPES,
    AgentTelemetryEventSchema,
    ResearchBrief,
    check_telemetry_event,
    ingest_telemetry_event,
    validate_research_brief,
)

VALID_BRIEF = {
    "topic": "Vector Databases",
    "summary": "Vector databases store high-dimensional embeddings for semantic search.",
    "key_points": [
        "HNSW indexing enables sub-linear search",
        "pgvector adds vectors to PostgreSQL",
    ],
    "category": "technology",
    "confidence_score": 0.92,
}

# A fixed past timestamp, never `time.time()`.
VALID_TELEMETRY = {
    "event_id": "123e4567-e89b-12d3-a456-426614174000",
    "agent_id": "agent-01",
    "workflow_id": "wf-001",
    "timestamp": 1_700_000_000_000.0,
    "event_type": "TASK_COMPLETED",
    "metrics": {
        "cpu_usage_percent": 12.5,
        "memory_consumed_kb": 256,
        "tokens_generated": 480,
        "latency_ms": 1200,
    },
}


# ---------------------------------------------------------------------------
# describe('ResearchBriefSchema (Zod)')  ->  pydantic
# ---------------------------------------------------------------------------


def test_parses_a_valid_research_brief() -> None:
    result = validate_research_brief(VALID_BRIEF)
    assert result.topic == "Vector Databases"
    assert result.category == "technology"
    assert result.confidence_score == 0.92


def test_applies_default_empty_list_for_related_topics_when_omitted() -> None:
    result = ResearchBrief.model_validate(VALID_BRIEF)
    assert result.related_topics == []


def test_raises_a_human_readable_error_for_invalid_llm_output() -> None:
    with pytest.raises(ValueError, match="LLM output validation failed"):
        validate_research_brief(
            {
                "topic": "",
                "summary": "x",
                "key_points": [],
                "category": "tech",
                "confidence_score": 1.5,
            }
        )


def test_rejects_confidence_score_outside_0_1_range() -> None:
    with pytest.raises(ValueError):
        validate_research_brief({**VALID_BRIEF, "confidence_score": 1.5})


def test_rejects_invalid_category_enum_value() -> None:
    with pytest.raises(ValueError):
        validate_research_brief({**VALID_BRIEF, "category": "finance"})


def test_rejects_summary_shorter_than_10_characters() -> None:
    with pytest.raises(ValueError):
        validate_research_brief({**VALID_BRIEF, "summary": "Short"})


def test_rejects_more_than_five_key_points() -> None:
    with pytest.raises(ValueError):
        validate_research_brief({**VALID_BRIEF, "key_points": [f"point {i}" for i in range(6)]})


def test_error_message_names_the_offending_field() -> None:
    with pytest.raises(ValueError, match="confidence_score"):
        validate_research_brief({**VALID_BRIEF, "confidence_score": 42})


# ---------------------------------------------------------------------------
# describe('AgentTelemetryEventSchema (Valibot)')  ->  hand-rolled validator
# ---------------------------------------------------------------------------


def test_parses_a_valid_telemetry_event() -> None:
    result = ingest_telemetry_event(VALID_TELEMETRY)
    assert result.event_type == "TASK_COMPLETED"
    assert result.metrics.tokens_generated == 480


@pytest.mark.parametrize("event_type", EVENT_TYPES)
def test_accepts_all_valid_event_type_literals(event_type: str) -> None:
    result = ingest_telemetry_event({**VALID_TELEMETRY, "event_type": event_type})
    assert result.event_type == event_type


def test_raises_for_malformed_uuid_event_id() -> None:
    with pytest.raises(ValueError, match="Telemetry validation failure"):
        ingest_telemetry_event({**VALID_TELEMETRY, "event_id": "not-a-uuid"})


def test_raises_for_unknown_event_type_dlq_routing() -> None:
    with pytest.raises(ValueError, match="Telemetry validation failure"):
        ingest_telemetry_event({**VALID_TELEMETRY, "event_type": "UNKNOWN_EVENT"})


def test_schema_can_be_used_directly_for_raw_access() -> None:
    result = AgentTelemetryEventSchema.model_validate(VALID_TELEMETRY)
    assert result.agent_id == "agent-01"


def test_dlq_rejection_names_every_broken_field() -> None:
    errors = check_telemetry_event(
        {**VALID_TELEMETRY, "event_id": "nope", "event_type": "WAT", "timestamp": "yesterday"}
    )
    assert errors == [
        "event_id: expected a UUID string",
        "timestamp: expected a number",
        "event_type: expected one of TASK_STARTED, TOOL_INVOKED, TASK_COMPLETED, TASK_FAILED",
    ]


# ---------------------------------------------------------------------------
# The duality is only worth keeping if the two lanes agree. This is the proof.
# ---------------------------------------------------------------------------

VALID_METRICS: dict[str, object] = dict(VALID_TELEMETRY["metrics"])  # type: ignore[arg-type]

PARITY_CASES: list[tuple[str, object, bool]] = [
    ("valid event", VALID_TELEMETRY, True),
    (
        "uppercase uuid",
        {**VALID_TELEMETRY, "event_id": "123E4567-E89B-12D3-A456-426614174000"},
        True,
    ),
    ("integer timestamp", {**VALID_TELEMETRY, "timestamp": 1_700_000_000_000}, True),
    ("not an object", "just a string", False),
    ("missing event_id", {k: v for k, v in VALID_TELEMETRY.items() if k != "event_id"}, False),
    ("malformed uuid", {**VALID_TELEMETRY, "event_id": "not-a-uuid"}, False),
    (
        "uuid without dashes",
        {**VALID_TELEMETRY, "event_id": "123e4567e89b12d3a456426614174000"},
        False,
    ),
    ("unknown event type", {**VALID_TELEMETRY, "event_type": "UNKNOWN_EVENT"}, False),
    ("non-string agent id", {**VALID_TELEMETRY, "agent_id": 7}, False),
    ("string timestamp", {**VALID_TELEMETRY, "timestamp": "yesterday"}, False),
    ("metrics not an object", {**VALID_TELEMETRY, "metrics": None}, False),
    (
        "metric field missing",
        {
            **VALID_TELEMETRY,
            "metrics": {k: v for k, v in VALID_METRICS.items() if k != "latency_ms"},
        },
        False,
    ),
    (
        "metric field is a string",
        {**VALID_TELEMETRY, "metrics": {**VALID_METRICS, "tokens_generated": "480"}},
        False,
    ),
    (
        "boolean metric",
        {**VALID_TELEMETRY, "metrics": {**VALID_METRICS, "latency_ms": True}},
        False,
    ),
]


def _pydantic_accepts(raw: object) -> bool:
    try:
        AgentTelemetryEventSchema.model_validate(raw)
    except Exception:
        return False
    return True


@pytest.mark.parametrize(
    ("raw", "expected_valid"),
    [(raw, ok) for _, raw, ok in PARITY_CASES],
    ids=[name for name, _, _ in PARITY_CASES],
)
def test_hand_rolled_and_pydantic_lanes_agree(raw: object, expected_valid: bool) -> None:
    hand_rolled_ok = not check_telemetry_event(raw)
    assert hand_rolled_ok is expected_valid
    assert _pydantic_accepts(raw) is expected_valid
