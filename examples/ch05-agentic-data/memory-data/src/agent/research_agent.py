"""The research agent: the pipeline that wires ch05's three patterns together.

    ingest (§5.2) -> structured generation (§5.3, pydantic)
                  -> embed (§5.4 input)
                  -> telemetry (§5.3, hand-rolled validator)

Every step that reads a timestamp takes the pipeline's injectable `clock`, so
`tests/test_research_agent.py` runs the whole pipeline against a fixed past
instant and asserts on exact numbers.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

from clock import Clock, real_clock
from ingestion_types import NormalizedIngestionResult
from llm import Generated, embed_text, generate_object
from validation.schemas import AgentTelemetryEvent, ResearchBrief, ingest_telemetry_event

AGENT_ID = "research-agent-01"
WORKFLOW_ID = "ch05-data-stack-demo"

# Namespace for deterministic event ids. The TypeScript original calls
# `randomUUID()`; a uuid5 keyed on (workflow, agent, sequence) is still a
# well-formed UUID but is reproducible, which the offline test suite needs.
EVENT_NAMESPACE = uuid.UUID("6b1f0d4e-6b0e-5f4a-9a2c-0d1a7f5c3b21")

_SLUG_RE = re.compile(r"\s+")


def ingest_topic(topic: str, *, clock: Clock = real_clock) -> NormalizedIngestionResult:
    """Simplified `AgenticIngestionOrchestrator` (ch05 §5.2).

    The production version routes to FireCrawl or LlamaParse. Here the LLM
    itself generates the normalised content, so no extra API keys are needed —
    but every backend still returns this one shape.
    """
    return NormalizedIngestionResult(
        source_id=f"topic:{_SLUG_RE.sub('-', topic.lower())}",
        content_type="generated",
        raw_markdown=f"# Research Topic: {topic}\n\nInitiating structured research pipeline...",
        extraction_timestamp=clock(),
        metadata={"topic": topic, "pipelineStep": "ingestion"},
    )


def get_embedding(text: str) -> list[float]:
    """Produce the vector used to store and retrieve memories (ch05 §5.4).

    Live: `text-embedding-3-small`, 1536 dimensions. Offline: the deterministic
    pseudo-embedding from `llm.py`, same dimensionality.
    """
    return embed_text(text)


def _simulated_metrics(sequence: int) -> tuple[float, float]:
    """CPU / memory numbers for the telemetry event. The TypeScript original
    uses `Math.random()`; this port derives them from the event's sequence
    number so a run — and a test — is reproducible."""
    cpu_usage_percent = 5.0 + (sequence * 7) % 20
    memory_consumed_kb = 128.0 + (sequence * 97) % 512
    return cpu_usage_percent, memory_consumed_kb


def build_telemetry_event(
    event_type: str,
    latency_ms: float,
    tokens_generated: int = 0,
    *,
    sequence: int,
    clock: Clock = real_clock,
) -> AgentTelemetryEvent:
    cpu_usage_percent, memory_consumed_kb = _simulated_metrics(sequence)
    return ingest_telemetry_event(
        {
            "event_id": str(uuid.uuid5(EVENT_NAMESPACE, f"{WORKFLOW_ID}:{AGENT_ID}:{sequence}")),
            "agent_id": AGENT_ID,
            "workflow_id": WORKFLOW_ID,
            "timestamp": clock(),
            "event_type": event_type,
            "metrics": {
                "cpu_usage_percent": cpu_usage_percent,
                "memory_consumed_kb": memory_consumed_kb,
                "tokens_generated": tokens_generated,
                "latency_ms": latency_ms,
            },
        }
    )


@dataclass(frozen=True)
class ResearchResult:
    ingestion: NormalizedIngestionResult
    brief: ResearchBrief
    embedding: list[float]
    telemetry: list[AgentTelemetryEvent]
    live: bool


# Canned offline briefs for the demo's three topics — the ch05 equivalent of
# ch03's scripted `MockLlm` replies. Real content, not lorem ipsum, so the
# offline Phase 2 retrieval ranks for a real reason: the query "hybrid memory
# scoring with recency decay" genuinely overlaps the first brief most.
OFFLINE_BRIEFS: dict[str, ResearchBrief] = {
    "vector databases and semantic search": ResearchBrief(
        topic="vector databases and semantic search",
        summary=(
            "Vector databases store high-dimensional embeddings and answer nearest-neighbour "
            "queries with approximate indexes. Production retrieval rarely ranks on similarity "
            "alone: a hybrid scoring pass blends cosine similarity with recency decay and an "
            "explicit importance weight."
        ),
        key_points=[
            "HNSW and IVF indexes trade recall for sub-linear query latency.",
            "pgvector puts embeddings and relational rows in one PostgreSQL transaction.",
            "Hybrid scoring beats pure similarity when memories go stale.",
        ],
        category="technology",
        confidence_score=0.82,
        related_topics=["approximate nearest neighbour", "retrieval augmented generation"],
    ),
    "schema validation in LLM pipelines": ResearchBrief(
        topic="schema validation in LLM pipelines",
        summary=(
            "Every boundary between a probabilistic component and a deterministic one needs a "
            "schema. Validating model output before a tool or database sees it turns a "
            "hallucinated shape into a typed error the model can correct on the next turn."
        ),
        key_points=[
            "Compile the schema into the request so decoding is constrained, not just checked.",
            "Return validation failures to the model as text it can act on.",
            "Route malformed high-frequency events to a dead-letter queue, never to a crash.",
        ],
        category="technology",
        confidence_score=0.78,
        related_topics=["structured output", "dead-letter queues"],
    ),
    "knowledge graphs for agentic reasoning": ResearchBrief(
        topic="knowledge graphs for agentic reasoning",
        summary=(
            "Knowledge graphs encode entities and the typed relations between them, which lets "
            "an agent answer multi-hop questions that flat vector retrieval cannot. They "
            "complement embeddings rather than replacing them."
        ),
        key_points=[
            "Typed edges make multi-hop traversal explainable.",
            "Graph plus vector retrieval covers both precise joins and fuzzy recall.",
            "Entity resolution is the hard part of building the graph.",
        ],
        category="technology",
        confidence_score=0.68,
        related_topics=["entity resolution", "graph retrieval"],
    ),
}


def offline_brief(topic: str) -> ResearchBrief:
    """The deterministic brief used when no `OPENAI_API_KEY` is set — and when
    a live call fails. A canned brief for the demo topics, otherwise a
    template derived from the topic string alone: no clock, no randomness, so
    the demo and the tests see identical content every run."""
    canned = OFFLINE_BRIEFS.get(topic)
    if canned is not None:
        return canned  # ResearchBrief is frozen, so sharing it is safe
    return ResearchBrief(
        topic=topic,
        summary=(
            f"Offline brief for {topic}. Generated from a deterministic template because no "
            f"OPENAI_API_KEY was available, so the pipeline shape is exercised end to end "
            f"without a network call."
        ),
        key_points=[
            f"{topic} is normalised into a NormalizedIngestionResult before any agent sees it.",
            "The brief is validated by pydantic at the probabilistic/deterministic boundary.",
            "The summary is embedded and stored in the hybrid memory vault.",
        ],
        category="technology",
        confidence_score=0.75,
        related_topics=["schema validation", "hybrid retrieval"],
    )


def build_prompt(topic: str) -> str:
    return (
        "You are a research assistant. Produce a concise, accurate research brief about the "
        f'following topic: "{topic}". Be factual and specific.'
    )


def research_topic(topic: str, *, clock: Clock = real_clock) -> ResearchResult:
    """Full research pipeline for a single topic:
    ingest -> LLM structured generation (pydantic-validated) -> embed -> telemetry.
    """
    telemetry: list[AgentTelemetryEvent] = []
    pipeline_start = clock()

    # Step 1: ingest
    telemetry.append(build_telemetry_event("TASK_STARTED", 0, sequence=1, clock=clock))
    ingestion = ingest_topic(topic, clock=clock)

    # Step 2: generate the structured research brief against the pydantic schema
    telemetry.append(
        build_telemetry_event("TOOL_INVOKED", clock() - pipeline_start, sequence=2, clock=clock)
    )
    generated: Generated[ResearchBrief] = generate_object(
        ResearchBrief, build_prompt(topic), fallback=offline_brief(topic)
    )
    brief = generated.value

    # Step 3: embed the summary for memory storage
    embedding = get_embedding(f"{brief.topic}: {brief.summary}")

    # Step 4: emit completion telemetry (hand-rolled validator lane)
    telemetry.append(
        build_telemetry_event(
            "TASK_COMPLETED",
            clock() - pipeline_start,
            generated.total_tokens,
            sequence=3,
            clock=clock,
        )
    )

    return ResearchResult(
        ingestion=ingestion,
        brief=brief,
        embedding=embedding,
        telemetry=telemetry,
        live=generated.live,
    )
