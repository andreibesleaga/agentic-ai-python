"""Live smoke tests: real OpenAI calls for both seam touchpoints.

Excluded by default via the root pytest marker filter (`-m "not live"`). Run
explicitly with a real key:

    OPENAI_API_KEY=sk-... uv run pytest -m live \
        examples/ch05-agentic-data/memory-data/tests/live -q
"""

from __future__ import annotations

import pytest
from agent.research_agent import build_prompt, offline_brief, research_topic
from llm import EMBEDDING_DIM, embed_text, generate_object, has_api_key, pseudo_embedding
from memory.hybrid_vault import HybridMemoryVault, cosine_similarity
from validation.schemas import ResearchBrief

pytestmark = pytest.mark.live

TOPIC = "vector databases and semantic search"


@pytest.fixture(autouse=True)
def _require_key() -> None:
    assert has_api_key(), "OPENAI_API_KEY must be set for live smoke tests"


def test_embeddings_come_back_from_the_real_model() -> None:
    vector = embed_text(TOPIC)
    assert len(vector) == EMBEDDING_DIM
    # A real embedding is not the offline stand-in.
    assert vector != pseudo_embedding(TOPIC)
    # ...and it is at least roughly unit-length, as OpenAI's are.
    assert cosine_similarity(vector, vector) == pytest.approx(1.0)


def test_real_embeddings_place_related_text_closer_than_unrelated() -> None:
    query = embed_text("hybrid memory scoring with recency decay")
    related = embed_text("ranking retrieved memories by similarity and freshness")
    unrelated = embed_text("a recipe for sourdough bread")
    assert cosine_similarity(query, related) > cosine_similarity(query, unrelated)


def test_structured_generation_returns_a_valid_brief() -> None:
    result = generate_object(ResearchBrief, build_prompt(TOPIC), fallback=offline_brief(TOPIC))
    assert result.live, "expected a real structured-output call"
    assert result.total_tokens > 0
    assert isinstance(result.value, ResearchBrief)
    assert result.value.summary
    assert 1 <= len(result.value.key_points) <= 5
    assert 0.0 <= result.value.confidence_score <= 1.0


def test_full_pipeline_stores_and_retrieves_live() -> None:
    result = research_topic(TOPIC)
    assert result.live
    assert [e.event_type for e in result.telemetry] == [
        "TASK_STARTED",
        "TOOL_INVOKED",
        "TASK_COMPLETED",
    ]

    vault = HybridMemoryVault()
    vault.store(
        f"{result.brief.topic}: {result.brief.summary}",
        result.embedding,
        round(result.brief.confidence_score * 10),
    )
    (retrieved,) = vault.retrieve(embed_text("hybrid memory scoring with recency decay"), 1)
    assert retrieved.entry.id == "mem_1"
    assert retrieved.hybrid_score > 0
