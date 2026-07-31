"""HybridMemoryVault: in-memory implementation of the AgentMemoryVault
pattern from ch05 §5.4.

The chapter's production version uses pgvector inside PostgreSQL. This
implementation replaces the SQL query with pure Python, preserving the
identical alpha/beta/gamma hybrid scoring algorithm:

    score = (alpha x cosine_similarity)
          + (beta  x exp(-lambda x age_in_seconds))   # recency decay
          + (gamma x (importance / 10))               # explicit importance

Tunable hyperparameters of the agent's "psyche" (ch05 §5.4 commentary):
    alpha = 0.70  semantic relevance — how well the memory matches the query
    beta  = 0.20  temporal recency   — newer memories score higher
    gamma = 0.10  explicit weight    — memories marked important are boosted

The one deliberate difference from the TypeScript original: `store` and
`retrieve` take an injectable `now` (and the vault an injectable `clock`), so
the decay term can be tested against fixed past timestamps instead of the
wall clock. The arithmetic is otherwise line-for-line the same.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from clock import MS_PER_SECOND, Clock, real_clock


@dataclass
class MemoryEntry:
    id: str
    content: str
    embedding: list[float]
    importance: int  # 1-10
    created_at: float  # Unix ms


@dataclass(frozen=True)
class RetrievedMemory:
    """The retrieval result shape from ch05 §5.4 — the three scoring terms are
    returned alongside the entry so the ranking stays inspectable (TypeScript:
    `entry` / `hybridScore` / `cosineSimilarity` / `recencyDecay`)."""

    entry: MemoryEntry
    hybrid_score: float
    cosine_similarity: float
    recency_decay: float


# Decay constant lambda: matches ch05's pgvector formula exp(-0.00005 * ageInSeconds).
DECAY_LAMBDA = 0.00005

# Hyperparameters: same constants as ch05 §5.4.
ALPHA = 0.70  # semantic relevance
BETA = 0.20  # temporal recency
GAMMA = 0.10  # explicit importance


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        raise ValueError("Vector dimension mismatch")
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for x, y in zip(a, b, strict=True):
        dot += x * y
        norm_a += x * x
        norm_b += y * y
    denom = math.sqrt(norm_a) * math.sqrt(norm_b)
    return 0.0 if denom == 0 else dot / denom


class HybridMemoryVault:
    def __init__(self, clock: Clock = real_clock) -> None:
        self._memories: list[MemoryEntry] = []
        self._next_id = 1
        self._clock = clock

    def store(
        self,
        content: str,
        embedding: list[float],
        importance: int = 1,
        *,
        now: float | None = None,
    ) -> str:
        entry_id = f"mem_{self._next_id}"
        self._next_id += 1
        self._memories.append(
            MemoryEntry(
                id=entry_id,
                content=content,
                embedding=list(embedding),
                importance=importance,
                created_at=self._clock() if now is None else now,
            )
        )
        return entry_id

    def retrieve(
        self,
        query_embedding: list[float],
        limit: int = 5,
        *,
        now: float | None = None,
    ) -> list[RetrievedMemory]:
        """Hybrid retrieval: cosine similarity + exponential recency decay +
        explicit importance weighting, computed in a single pass. Mirrors the
        SQL query in `AgentMemoryVault.retrieveRelevantContext` (ch05 §5.4).
        """
        current = self._clock() if now is None else now

        scored: list[RetrievedMemory] = []
        for entry in self._memories:
            age_in_seconds = (current - entry.created_at) / MS_PER_SECOND
            similarity = cosine_similarity(query_embedding, entry.embedding)
            recency = math.exp(-DECAY_LAMBDA * age_in_seconds)
            importance_w = entry.importance / 10

            hybrid_score = ALPHA * similarity + BETA * recency + GAMMA * importance_w

            scored.append(
                RetrievedMemory(
                    entry=entry,
                    hybrid_score=hybrid_score,
                    cosine_similarity=similarity,
                    recency_decay=recency,
                )
            )

        scored.sort(key=lambda r: r.hybrid_score, reverse=True)
        return scored[:limit]

    def size(self) -> int:
        return len(self._memories)

    def purge(self) -> None:
        self._memories = []
        self._next_id = 1
