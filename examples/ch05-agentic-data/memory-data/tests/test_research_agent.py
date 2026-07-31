"""End-to-end tests for the research pipeline (§5.2 -> §5.3 -> §5.4).

The whole pipeline runs against a `FixedClock` pinned to a past instant, so
timestamps, latencies and the recency term are all exact values rather than
"roughly now".
"""

from __future__ import annotations

import pytest
from agent.research_agent import (
    AGENT_ID,
    WORKFLOW_ID,
    get_embedding,
    ingest_topic,
    offline_brief,
    research_topic,
)
from clock import FixedClock
from llm import EMBEDDING_DIM, pseudo_embedding
from memory.hybrid_vault import HybridMemoryVault
from validation.schemas import UUID_RE, ResearchBrief, validate_research_brief

T0 = 1_700_000_000_000.0
DEMO_QUERY = "hybrid memory scoring with recency decay"


@pytest.fixture(autouse=True)
def _no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


# ---------------------------------------------------------------------------
# §5.2 ingestion
# ---------------------------------------------------------------------------


def test_ingest_topic_returns_the_normalised_shape() -> None:
    result = ingest_topic("vector databases and semantic search", clock=FixedClock(T0))
    assert result.source_id == "topic:vector-databases-and-semantic-search"
    assert result.content_type == "generated"
    assert result.raw_markdown.startswith("# Research Topic: vector databases")
    assert result.extraction_timestamp == T0
    assert result.metadata == {
        "topic": "vector databases and semantic search",
        "pipelineStep": "ingestion",
    }
    assert result.confidence_score is None


# ---------------------------------------------------------------------------
# §5.3 structured generation + telemetry
# ---------------------------------------------------------------------------


def test_offline_brief_satisfies_the_schema() -> None:
    for topic in (
        "vector databases and semantic search",
        "schema validation in LLM pipelines",
        "knowledge graphs for agentic reasoning",
        "a topic with no canned brief",
    ):
        brief = offline_brief(topic)
        assert validate_research_brief(brief.model_dump()) == brief


def test_offline_brief_is_deterministic() -> None:
    assert offline_brief("anything at all") == offline_brief("anything at all")


def test_research_topic_runs_the_full_pipeline_offline() -> None:
    result = research_topic("schema validation in LLM pipelines", clock=FixedClock(T0))

    assert result.live is False
    assert isinstance(result.brief, ResearchBrief)
    assert result.ingestion.source_id == "topic:schema-validation-in-llm-pipelines"
    assert len(result.embedding) == EMBEDDING_DIM


def test_telemetry_events_are_emitted_in_order() -> None:
    result = research_topic("schema validation in LLM pipelines", clock=FixedClock(T0))
    assert [e.event_type for e in result.telemetry] == [
        "TASK_STARTED",
        "TOOL_INVOKED",
        "TASK_COMPLETED",
    ]
    for event in result.telemetry:
        assert event.agent_id == AGENT_ID
        assert event.workflow_id == WORKFLOW_ID
        assert UUID_RE.match(event.event_id)
        assert event.timestamp == T0


def test_telemetry_event_ids_are_deterministic_and_distinct() -> None:
    first = research_topic("a topic", clock=FixedClock(T0))
    second = research_topic("a topic", clock=FixedClock(T0))
    ids = [e.event_id for e in first.telemetry]
    assert ids == [e.event_id for e in second.telemetry]
    assert len(set(ids)) == 3


def test_offline_latency_is_zero_under_a_frozen_clock() -> None:
    completed = research_topic("a topic", clock=FixedClock(T0)).telemetry[-1]
    assert completed.metrics.latency_ms == 0.0
    assert completed.metrics.tokens_generated == 0.0


# ---------------------------------------------------------------------------
# §5.4 the pipeline feeding the vault — what main.py does, asserted
# ---------------------------------------------------------------------------


def test_embedding_is_the_pseudo_embedding_of_topic_and_summary() -> None:
    result = research_topic("knowledge graphs for agentic reasoning", clock=FixedClock(T0))
    expected = pseudo_embedding(f"{result.brief.topic}: {result.brief.summary}")
    assert result.embedding == expected


def test_demo_query_retrieves_the_vector_database_brief_first() -> None:
    """The offline demo ranks for a real reason, not by insertion order: the
    retrieval query overlaps the vector-database brief most."""
    clock = FixedClock(T0)
    vault = HybridMemoryVault(clock=clock)
    for topic in (
        "vector databases and semantic search",
        "schema validation in LLM pipelines",
        "knowledge graphs for agentic reasoning",
    ):
        result = research_topic(topic, clock=clock)
        vault.store(
            f"{result.brief.topic}: {result.brief.summary}",
            result.embedding,
            round(result.brief.confidence_score * 10),
        )

    retrieved = vault.retrieve(get_embedding(DEMO_QUERY), 3)
    assert len(retrieved) == 3
    assert retrieved[0].entry.content.startswith("vector databases and semantic search")
    assert retrieved[0].cosine_similarity > retrieved[1].cosine_similarity
    # A frozen clock means every memory is brand new: recency cannot skew this.
    assert all(r.recency_decay == pytest.approx(1.0) for r in retrieved)
