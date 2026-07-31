"""Port of the TypeScript `tests/memory.test.ts`, case for case, plus the
decay cases the injectable clock makes possible.

Every test that touches age passes an explicit `now` (or a `FixedClock` built
on a fixed past instant), so not one assertion here reads the wall clock.
"""

from __future__ import annotations

import math

import pytest
from clock import FixedClock
from memory.hybrid_vault import (
    ALPHA,
    BETA,
    DECAY_LAMBDA,
    GAMMA,
    HybridMemoryVault,
    RetrievedMemory,
    cosine_similarity,
)

# A fixed instant in the past (2023-11-14T22:13:20Z) — never the wall clock.
T0 = 1_700_000_000_000.0
ONE_HOUR_MS = 3_600_000.0
ONE_DAY_MS = 86_400_000.0


def make_vec(dims: int, value: float) -> list[float]:
    return [value] * dims


def make_unit_vec(dims: int, hot_index: int) -> list[float]:
    return [1.0 if i == hot_index else 0.0 for i in range(dims)]


@pytest.fixture
def vault() -> HybridMemoryVault:
    """A vault whose clock is frozen at T0 — the `beforeEach` of the TS suite,
    minus the wall clock."""
    return HybridMemoryVault(clock=FixedClock(T0))


# ---------------------------------------------------------------------------
# describe('cosineSimilarity')
# ---------------------------------------------------------------------------


def test_cosine_returns_one_for_identical_vectors() -> None:
    v = [1.0, 2.0, 3.0, 4.0]
    assert cosine_similarity(v, v) == pytest.approx(1.0)


def test_cosine_returns_zero_for_orthogonal_vectors() -> None:
    a = make_unit_vec(4, 0)  # [1, 0, 0, 0]
    b = make_unit_vec(4, 1)  # [0, 1, 0, 0]
    assert cosine_similarity(a, b) == pytest.approx(0.0)


def test_cosine_returns_minus_one_for_opposite_unit_vectors() -> None:
    assert cosine_similarity([1.0, 0.0], [-1.0, 0.0]) == pytest.approx(-1.0)


def test_cosine_returns_zero_for_a_zero_vector() -> None:
    assert cosine_similarity([0.0, 0.0, 0.0], [1.0, 2.0, 3.0]) == 0


def test_cosine_raises_for_mismatched_dimensions() -> None:
    with pytest.raises(ValueError, match="dimension mismatch"):
        cosine_similarity([1.0, 2.0], [1.0, 2.0, 3.0])


# ---------------------------------------------------------------------------
# describe('HybridMemoryVault')
# ---------------------------------------------------------------------------


def test_starts_empty(vault: HybridMemoryVault) -> None:
    assert vault.size() == 0


def test_stores_entries_and_increments_size(vault: HybridMemoryVault) -> None:
    vault.store("memory one", make_vec(4, 0.5))
    vault.store("memory two", make_vec(4, 0.5))
    assert vault.size() == 2


def test_returns_entries_sorted_by_hybrid_score_descending(vault: HybridMemoryVault) -> None:
    # Store a highly similar memory and a dissimilar one.
    vault.store("relevant", make_unit_vec(4, 0))
    vault.store("irrelevant", make_unit_vec(4, 1))

    results = vault.retrieve(make_unit_vec(4, 0), 2)
    assert results[0].entry.content == "relevant"
    assert results[1].entry.content == "irrelevant"
    assert results[0].hybrid_score > results[1].hybrid_score


def test_respects_the_limit_parameter(vault: HybridMemoryVault) -> None:
    for i in range(10):
        vault.store(f"memory {i}", make_vec(4, i * 0.1))
    results = vault.retrieve(make_vec(4, 0.5), 3)
    assert len(results) == 3


def test_importance_weighting_boosts_high_importance_entries(vault: HybridMemoryVault) -> None:
    # Two entries with identical embeddings, different importance.
    vec = make_unit_vec(4, 0)
    vault.store("low importance", vec, 1)
    vault.store("high importance", vec, 10)

    results = vault.retrieve(vec, 2)
    high = next(r for r in results if r.entry.content == "high importance")
    low = next(r for r in results if r.entry.content == "low importance")
    assert high.hybrid_score > low.hybrid_score


def test_hybrid_score_is_bounded_in_a_reasonable_range(vault: HybridMemoryVault) -> None:
    vault.store("test", make_unit_vec(4, 0), 5)
    results = vault.retrieve(make_unit_vec(4, 0), 1)
    assert results[0].hybrid_score > 0
    assert results[0].hybrid_score <= 1.1  # alpha + beta + gamma = 1.0 max


def test_purge_clears_all_memories(vault: HybridMemoryVault) -> None:
    vault.store("one", make_vec(4, 1))
    vault.store("two", make_vec(4, 2))
    vault.purge()
    assert vault.size() == 0
    assert vault.retrieve(make_vec(4, 1)) == []


def test_cosine_field_on_retrieved_result_matches_direct_computation(
    vault: HybridMemoryVault,
) -> None:
    stored = make_unit_vec(4, 0)
    query = make_unit_vec(4, 0)
    vault.store("test", stored)
    (result,) = vault.retrieve(query, 1)
    assert result.cosine_similarity == pytest.approx(cosine_similarity(stored, query))


def test_ids_are_sequential_and_reset_on_purge(vault: HybridMemoryVault) -> None:
    assert vault.store("a", make_vec(4, 1)) == "mem_1"
    assert vault.store("b", make_vec(4, 1)) == "mem_2"
    vault.purge()
    assert vault.store("c", make_vec(4, 1)) == "mem_1"


# ---------------------------------------------------------------------------
# Constants and result shape — the manuscript prints these numbers, so they
# are asserted rather than merely commented.
# ---------------------------------------------------------------------------


def test_scoring_constants_match_the_chapter() -> None:
    assert DECAY_LAMBDA == 0.00005
    assert ALPHA == 0.70
    assert BETA == 0.20
    assert GAMMA == 0.10
    assert math.isclose(ALPHA + BETA + GAMMA, 1.0)


def test_retrieved_memory_keeps_the_four_field_shape() -> None:
    assert [f.name for f in RetrievedMemory.__dataclass_fields__.values()] == [
        "entry",
        "hybrid_score",
        "cosine_similarity",
        "recency_decay",
    ]


# ---------------------------------------------------------------------------
# Recency decay — only testable because `now` is injectable.
# ---------------------------------------------------------------------------


def test_recency_decay_is_one_for_a_brand_new_memory(vault: HybridMemoryVault) -> None:
    vault.store("fresh", make_unit_vec(4, 0), now=T0)
    (result,) = vault.retrieve(make_unit_vec(4, 0), 1, now=T0)
    assert result.recency_decay == pytest.approx(1.0)


def test_recency_decay_matches_exp_minus_lambda_age(vault: HybridMemoryVault) -> None:
    vault.store("hour old", make_unit_vec(4, 0), now=T0)
    (result,) = vault.retrieve(make_unit_vec(4, 0), 1, now=T0 + ONE_HOUR_MS)
    assert result.recency_decay == pytest.approx(math.exp(-DECAY_LAMBDA * 3600))
    assert result.recency_decay == pytest.approx(0.8352702114, abs=1e-9)


def test_hybrid_score_equals_the_chapter_formula(vault: HybridMemoryVault) -> None:
    vec = make_unit_vec(4, 0)
    vault.store("exact", vec, 10, now=T0)
    (result,) = vault.retrieve(vec, 1, now=T0 + ONE_HOUR_MS)

    expected = ALPHA * 1.0 + BETA * math.exp(-DECAY_LAMBDA * 3600) + GAMMA * (10 / 10)
    assert result.hybrid_score == pytest.approx(expected)


def test_older_memory_decays_below_a_newer_one(vault: HybridMemoryVault) -> None:
    vec = make_unit_vec(4, 0)
    vault.store("old", vec, now=T0 - ONE_DAY_MS)
    vault.store("new", vec, now=T0)

    results = vault.retrieve(vec, 2, now=T0)
    assert [r.entry.content for r in results] == ["new", "old"]
    assert results[0].recency_decay > results[1].recency_decay


def test_recency_can_outrank_similarity_when_similarity_is_close(
    vault: HybridMemoryVault,
) -> None:
    """The whole point of the beta term: at near-equal cosine, the fresher
    memory wins. A 30-day-old memory loses ~0.04 of hybrid score."""
    vec = make_unit_vec(4, 0)
    vault.store("stale", vec, now=T0 - 30 * ONE_DAY_MS)
    vault.store("fresh", vec, now=T0)

    by_content = {r.entry.content: r for r in vault.retrieve(vec, 2, now=T0)}
    gap = by_content["fresh"].hybrid_score - by_content["stale"].hybrid_score
    assert gap == pytest.approx(BETA * (1.0 - math.exp(-DECAY_LAMBDA * 30 * 86_400)))


def test_vault_clock_supplies_created_at_when_now_is_omitted() -> None:
    """`store()` with no explicit `now` falls back to the injected clock, never
    to the wall clock."""
    vault = HybridMemoryVault(clock=FixedClock(T0))
    vault.store("clocked", make_unit_vec(4, 0))
    (result,) = vault.retrieve(make_unit_vec(4, 0), 1)
    assert result.entry.created_at == T0
    assert result.recency_decay == pytest.approx(1.0)
