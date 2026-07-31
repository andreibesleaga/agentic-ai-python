"""Tests for the `llm.py` seam: the deterministic pseudo-embedding, the
three-branch offline-fallback invariant, and the strict JSON Schema handed to
OpenAI's structured-output mode.

The invariant under test is the one the whole repo relies on: *no key* and
*key present but the call failed* must produce the SAME deterministic output.
"""

from __future__ import annotations

import math
from typing import Any

import llm
import pytest
from llm import (
    EMBEDDING_DIM,
    embed_text,
    generate_object,
    has_api_key,
    openai_json_schema,
    pseudo_embedding,
)
from memory.hybrid_vault import cosine_similarity
from validation.schemas import ResearchBrief

FALLBACK = ResearchBrief(
    topic="offline",
    summary="A deterministic brief used when no provider call is possible.",
    key_points=["the seam falls back instead of raising"],
    category="technology",
    confidence_score=0.5,
)


@pytest.fixture(autouse=True)
def _no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test in this module starts keyless; the live-branch tests set the
    key themselves. Guarantees the suite is green on a developer box that has
    `OPENAI_API_KEY` exported."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


def _exploding_client() -> Any:
    raise RuntimeError("provider is on fire")


# ---------------------------------------------------------------------------
# pseudo_embedding — the reason offline vault tests can assert on numbers
# ---------------------------------------------------------------------------


def test_pseudo_embedding_is_a_pure_function_of_the_text() -> None:
    assert pseudo_embedding("hybrid memory") == pseudo_embedding("hybrid memory")


def test_pseudo_embedding_has_the_openai_dimensionality() -> None:
    assert len(pseudo_embedding("anything")) == EMBEDDING_DIM == 1536
    assert len(pseudo_embedding("anything", dim=64)) == 64


def test_pseudo_embedding_is_l2_normalised() -> None:
    vector = pseudo_embedding("vector databases and semantic search")
    assert math.sqrt(sum(v * v for v in vector)) == pytest.approx(1.0)
    assert cosine_similarity(vector, vector) == pytest.approx(1.0)


def test_pseudo_embedding_differs_for_different_text() -> None:
    assert pseudo_embedding("alpha") != pseudo_embedding("beta")


def test_pseudo_embedding_ignores_case_and_punctuation() -> None:
    assert pseudo_embedding("Recency Decay!") == pseudo_embedding("recency decay")


def test_pseudo_embedding_of_empty_text_is_the_zero_vector() -> None:
    vector = pseudo_embedding("   ", dim=32)
    assert vector == [0.0] * 32
    assert cosine_similarity(vector, pseudo_embedding("anything", dim=32)) == 0.0


def test_shared_vocabulary_scores_higher_than_unrelated_text() -> None:
    query = pseudo_embedding("hybrid memory scoring with recency decay")
    related = pseudo_embedding("hybrid scoring blends similarity with recency decay")
    unrelated = pseudo_embedding("entity resolution in knowledge graphs")
    assert cosine_similarity(query, related) > cosine_similarity(query, unrelated)


# ---------------------------------------------------------------------------
# The three-branch fallback invariant
# ---------------------------------------------------------------------------


def test_has_api_key_reads_the_environment_live(monkeypatch: pytest.MonkeyPatch) -> None:
    assert has_api_key() is False
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert has_api_key() is True


def test_embed_text_without_a_key_is_the_pseudo_embedding() -> None:
    assert embed_text("recency decay") == pseudo_embedding("recency decay")


def test_embed_text_falls_back_to_the_same_vector_when_the_call_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(llm, "_client", _exploding_client)
    assert embed_text("recency decay") == pseudo_embedding("recency decay")


def test_generate_object_without_a_key_returns_the_fallback() -> None:
    result = generate_object(ResearchBrief, "irrelevant prompt", fallback=FALLBACK)
    assert result.value == FALLBACK
    assert result.live is False
    assert result.total_tokens == 0


def test_generate_object_returns_the_same_fallback_when_the_call_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(llm, "_client", _exploding_client)
    result = generate_object(ResearchBrief, "irrelevant prompt", fallback=FALLBACK)
    assert result.value == FALLBACK
    assert result.live is False


def test_generate_object_falls_back_when_the_model_returns_an_invalid_object(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A schema-violating response is a fallback, not a raised exception."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(llm, "_client", lambda: _StubClient('{"topic": "only a topic"}'))
    result = generate_object(ResearchBrief, "prompt", fallback=FALLBACK)
    assert result.value == FALLBACK
    assert result.live is False


def test_generate_object_uses_a_valid_response(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(
        llm,
        "_client",
        lambda: _StubClient(FALLBACK.model_copy(update={"topic": "live"}).model_dump_json()),
    )
    result = generate_object(ResearchBrief, "prompt", fallback=FALLBACK)
    assert result.value.topic == "live"
    assert result.live is True
    assert result.total_tokens == 42


# ---------------------------------------------------------------------------
# The wire schema handed to OpenAI structured output
# ---------------------------------------------------------------------------


def test_openai_json_schema_is_strict_and_closed() -> None:
    payload = openai_json_schema(ResearchBrief)
    assert payload["name"] == "ResearchBrief"
    assert payload["strict"] is True

    schema = payload["schema"]
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])
    # `related_topics` has a default, but strict mode requires every key.
    assert "related_topics" in schema["required"]


def test_openai_json_schema_drops_keywords_strict_mode_rejects() -> None:
    schema = openai_json_schema(ResearchBrief)["schema"]
    flat = repr(schema)
    for keyword in ("minLength", "maxLength", "minimum", "maximum", "maxItems", "default"):
        assert keyword not in flat
    # ...but the descriptions that steer the model survive.
    assert "The research topic that was investigated." in flat


# ---------------------------------------------------------------------------
# A minimal stand-in for the `openai` client — no network, no SDK objects.
# ---------------------------------------------------------------------------


class _StubClient:
    def __init__(self, content: str) -> None:
        self.chat = _StubChat(content)


class _StubChat:
    def __init__(self, content: str) -> None:
        self.completions = _StubCompletions(content)


class _StubCompletions:
    def __init__(self, content: str) -> None:
        self._content = content

    def create(self, **_kwargs: Any) -> Any:
        message = type("Message", (), {"content": self._content})()
        choice = type("Choice", (), {"message": message})()
        usage = type("Usage", (), {"total_tokens": 42})()
        return type("Response", (), {"choices": [choice], "usage": usage})()
