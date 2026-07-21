"""Metrics accounting math with a fake clock -- zero flakiness (no wall clock)."""

from __future__ import annotations

from trace import FakeClock

import pytest
from llm import Usage
from metrics import MetricsCollector


def test_wall_ms_uses_injected_clock() -> None:
    clock = FakeClock([100.0, 340.0])
    m = MetricsCollector("test", clock)
    m.start()
    m.finish()
    assert m.snapshot().wall_ms == 240.0


def test_records_calls_and_tokens_split_by_kind() -> None:
    clock = FakeClock([0.0, 0.0])
    m = MetricsCollector("test", clock)
    m.start()
    m.record(Usage(prompt_tokens=10, completion_tokens=5), "coord")
    m.record(Usage(prompt_tokens=20, completion_tokens=8), "resolve", calls=2)
    m.finish()
    snap = m.snapshot()
    assert snap.llm_calls == 3
    assert snap.coord_calls == 1
    assert snap.resolve_calls == 2
    assert snap.prompt_tokens == 30
    assert snap.completion_tokens == 13
    assert snap.total_tokens == 43


def test_tickets_resolved_is_deduplicated_per_ticket_id() -> None:
    clock = FakeClock([0.0, 0.0])
    m = MetricsCollector("test", clock)
    m.start()
    m.resolve_ticket("T1")
    m.resolve_ticket("T1")
    m.resolve_ticket("T2")
    m.finish()
    assert m.tickets_resolved() == 2
    assert m.snapshot().tickets_resolved == 2


def test_fake_clock_repeats_final_value_when_exhausted() -> None:
    clock = FakeClock([5.0])
    assert clock.now() == 5.0
    assert clock.now() == 5.0
    assert clock.now() == 5.0


def test_fake_clock_requires_at_least_one_timestamp() -> None:
    with pytest.raises(ValueError, match="at least one timestamp"):
        FakeClock([])


def test_snapshot_archetype_label_is_preserved() -> None:
    m = MetricsCollector("hierarchical", FakeClock([0.0, 1.0]))
    m.start()
    m.finish()
    assert m.snapshot().archetype == "hierarchical"
