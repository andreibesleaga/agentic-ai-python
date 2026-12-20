"""Unit tests for src/checkpoint.py — port of tests/checkpoint.test.ts.

The store is a plain adapter over a directory, so each test builds one over
pytest's `tmp_path`: no environment monkeypatching, and the repo tree is never
written to. `CheckpointStore.from_env()` (the edge factory the CLI uses) gets
its own two cases.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from checkpoint import DEFAULT_CHECKPOINT_DIR, Checkpoint, CheckpointStore


@pytest.fixture
def store(tmp_path: Path) -> CheckpointStore:
    return CheckpointStore(tmp_path)


# ── load ──────────────────────────────────────────────────────────────────────


def test_returns_a_fresh_empty_checkpoint_for_an_unknown_thread_id(
    store: CheckpointStore,
) -> None:
    assert store.load("new-thread") == Checkpoint("new-thread", [], 0)


def test_returns_the_persisted_checkpoint_when_a_file_exists(store: CheckpointStore) -> None:
    saved = Checkpoint("existing", [{"role": "user", "content": "hello"}], 3)
    store.save(saved)
    assert store.load("existing") == saved


def test_round_trips_a_multi_entry_messages_array_intact(store: CheckpointStore) -> None:
    checkpoint = Checkpoint(
        "roundtrip",
        [
            {"role": "user", "content": "q1"},
            {"role": "assistant", "content": [{"type": "text", "text": "a1"}]},
            {"role": "user", "content": "q2"},
        ],
        2,
    )
    store.save(checkpoint)
    assert store.load("roundtrip") == checkpoint


def test_uses_thread_id_as_the_filename_key(store: CheckpointStore) -> None:
    store.save(Checkpoint("alpha", [], 1))
    store.save(Checkpoint("beta", [], 9))
    assert store.load("alpha").iter == 1
    assert store.load("beta").iter == 9


# ── save ──────────────────────────────────────────────────────────────────────


def test_writes_valid_json_to_disk(store: CheckpointStore, tmp_path: Path) -> None:
    checkpoint = Checkpoint("disk-test", [], 0)
    store.save(checkpoint)
    raw = (tmp_path / "disk-test.json").read_text(encoding="utf-8")
    assert json.loads(raw) == checkpoint.to_dict()


def test_on_disk_schema_matches_the_typescript_original(
    store: CheckpointStore, tmp_path: Path
) -> None:
    store.save(Checkpoint("schema", [{"role": "user", "content": "hi"}], 2))
    raw = json.loads((tmp_path / "schema.json").read_text(encoding="utf-8"))
    assert set(raw) == {"threadId", "messages", "iter"}
    assert raw["threadId"] == "schema"
    assert raw["iter"] == 2


def test_overwrites_an_existing_checkpoint_with_updated_state(store: CheckpointStore) -> None:
    store.save(Checkpoint("overwrite-me", [], 0))
    store.save(Checkpoint("overwrite-me", [{"role": "user", "content": "x"}], 1))
    checkpoint = store.load("overwrite-me")
    assert checkpoint.iter == 1
    assert len(checkpoint.messages) == 1


def test_creates_the_checkpoint_directory_if_it_does_not_exist(tmp_path: Path) -> None:
    nested = CheckpointStore(tmp_path / "deep" / "nested")
    nested.save(Checkpoint("mkdir-test", [], 0))
    assert nested.load("mkdir-test").iter == 0


@pytest.mark.parametrize("iteration", [0, 1, 5, 6])
def test_stores_iter_faithfully_across_a_save_load_cycle(
    store: CheckpointStore, iteration: int
) -> None:
    store.save(Checkpoint(f"iter-{iteration}", [], iteration))
    assert store.load(f"iter-{iteration}").iter == iteration


# ── thread id check ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("thread_id", ["../escape", "a/b", "", "a.b", "x" * 65, "a b", "..\\up"])
def test_a_thread_id_that_is_not_a_safe_file_name_is_rejected(
    tmp_path: Path, thread_id: str
) -> None:
    directory = tmp_path / "checkpoints"
    store = CheckpointStore(directory)
    with pytest.raises(ValueError, match="thread id"):
        store.load(thread_id)
    with pytest.raises(ValueError, match="thread id"):
        store.save(Checkpoint(thread_id, [], 0))
    assert not directory.exists()  # rejected before the directory is even created


@pytest.mark.parametrize("thread_id", ["a", "Thread_1-b", "x" * 64])
def test_a_thread_id_of_letters_digits_underscore_and_dash_is_accepted(
    store: CheckpointStore, thread_id: str
) -> None:
    store.save(Checkpoint(thread_id, [], 1))
    assert store.load(thread_id).iter == 1


# ── the edge factory ──────────────────────────────────────────────────────────


def test_from_env_honours_checkpoint_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHECKPOINT_DIR", str(tmp_path))
    assert CheckpointStore.from_env().directory == tmp_path


def test_from_env_defaults_inside_this_example(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CHECKPOINT_DIR", raising=False)
    assert CheckpointStore.from_env().directory == DEFAULT_CHECKPOINT_DIR
