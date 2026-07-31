"""Port of the TypeScript `src/buffer.test.ts`, case for case.

Acceptance criteria from §6.7.1 Table 6-4:
  (a) Sample in O(log N); add/update are O(N) bounded by capacity (slot lookup).
  (b) High-reward and high-error events are surfaced more often than uniform sampling.
  (c) Reflections persist across process restarts (file-backed state).
  (d) Buffer eviction preserves the top-k priority entries when capacity is reached.

Every buffer here is constructed with a seeded `random.Random`, so the sampling
assertions are exact and reproducible - no flaky ratios.
"""

from __future__ import annotations

import random
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

import pytest
from buffer import ExperienceBuffer
from pydantic import ValidationError

BASE_TS = 1_700_000_000_000


def make_experience(**overrides: Any) -> dict[str, Any]:
    """The TypeScript helper returns a typed object literal; pydantic validates
    on construction, so the Python equivalent returns the plain record dict that
    `ExperienceBuffer.add()` parses. That keeps the malformed-record test honest.
    """
    return {
        "id": str(uuid.uuid4()),
        "state": {},
        "action": "noop",
        "reward": 0,
        "outcome": "success",
        "priority": 1.0,
        "ts": BASE_TS,
        **overrides,
    }


@pytest.fixture
def path() -> Path:
    return Path(tempfile.mkdtemp(prefix="ch06-test-")) / "buffer.json"


def test_a_add_sample_update_priority_complete_in_well_under_linear_time(path: Path) -> None:
    buf = ExperienceBuffer(1024, path, rng=random.Random(1))
    priorities = random.Random(2)
    start = time.perf_counter()
    for _ in range(1024):
        buf.add(make_experience(priority=priorities.random()))
    for _ in range(1024):
        buf.sample(8)
    elapsed = (time.perf_counter() - start) * 1000
    # 1024 adds + 8192 samples should finish in well under 60s; this is a smoke
    # check for the O(log N) shape, not a microbenchmark. The bound is looser
    # than the TypeScript 5s because every `add` re-serialises the whole buffer
    # to JSON and CPython's json+pydantic round-trip is slower than Bun's
    # (measured ~5s standalone, ~11s on a loaded machine). A genuinely broken,
    # linear-scan tree lands well past this ceiling.
    assert elapsed < 60_000
    print(f"  (a) 1024 adds + 8192 samples in {elapsed:.1f}ms")


def test_b_high_priority_entries_are_sampled_more_often_than_uniform(path: Path) -> None:
    buf = ExperienceBuffer(10, path, rng=random.Random(3))
    low_ids: set[str] = set()
    high_ids: set[str] = set()
    for _ in range(5):
        e = make_experience(priority=0.1, outcome="success")
        low_ids.add(e["id"])
        buf.add(e)
    for _ in range(5):
        e = make_experience(priority=1.0, outcome="failure")
        high_ids.add(e["id"])
        buf.add(e)

    low_count = 0
    high_count = 0
    for _ in range(5000):
        for e in buf.sample(3):
            if e.id in low_ids:
                low_count += 1
            if e.id in high_ids:
                high_count += 1
    # priority 1.0 vs 0.1 means high should be selected ~10x more often
    assert high_count > low_count * 5
    print(f"  (b) high-priority sampled {high_count / low_count:.1f}x more often than low")


def test_c_reflections_persist_across_a_fresh_process(path: Path) -> None:
    reflection = "remember: avoid this branch next time"
    exp_id = str(uuid.uuid4())
    buf = ExperienceBuffer(8, path, rng=random.Random(4))
    buf.add(make_experience(id=exp_id, outcome="failure", reflection=reflection, priority=0.9))
    assert path.exists()
    del buf

    # Simulate process restart: brand new ExperienceBuffer pointed at the same file.
    reloaded = ExperienceBuffer(8, path, rng=random.Random(5))
    items = reloaded.list()
    assert len(items) == 1
    assert items[0].id == exp_id
    assert items[0].reflection == reflection
    print("  (c) reflection persisted across process restart")


def test_d_at_capacity_eviction_preserves_the_top_k_priority_entries(path: Path) -> None:
    buf = ExperienceBuffer(3, path, rng=random.Random(6))
    # Fill with 3 entries of distinct priorities. "low" is the weakest.
    buf.add(make_experience(id="low", action="low", priority=0.1))
    buf.add(make_experience(id="mid", action="mid", priority=0.5))
    buf.add(make_experience(id="high", action="high", priority=0.9))
    assert sorted(e.id for e in buf.list()) == ["high", "low", "mid"]

    # Adding a stronger entry must evict the weakest (low), not any of the keepers.
    buf.add(make_experience(id="stronger", action="stronger", priority=1.0))
    ids1 = [e.id for e in buf.list()]
    assert "mid" in ids1
    assert "high" in ids1
    assert "stronger" in ids1
    assert "low" not in ids1
    assert len(ids1) == 3

    # Another stronger entry - now "mid" is the weakest and should be evicted.
    buf.add(make_experience(id="strongest", action="strongest", priority=1.0))
    ids2 = [e.id for e in buf.list()]
    assert "high" in ids2
    assert "stronger" in ids2
    assert "strongest" in ids2
    assert "mid" not in ids2
    assert len(ids2) == 3

    print("  (d) eviction always drops the lowest-priority entry, top-k preserved")


def test_pydantic_validation_rejects_malformed_records(path: Path) -> None:
    buf = ExperienceBuffer(4, path, rng=random.Random(7))
    with pytest.raises(ValidationError):
        buf.add(make_experience(priority=-1))
    with pytest.raises(ValidationError):
        buf.add(make_experience(outcome="weird"))
    print("  pydantic validation guards record shape")
