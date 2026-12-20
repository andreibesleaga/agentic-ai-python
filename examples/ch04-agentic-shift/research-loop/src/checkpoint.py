"""Durable state (ch04 research-loop).

Teaching point: an agent that cannot be killed and resumed is a demo, not a
system. One JSON file per thread, rewritten after every super-step, is the
smallest honest form of checkpointing — and it is enough to make the loop
crash-resumable.

:class:`CheckpointStore` is a thin file-system adapter built at the edge and
passed into the loop, so the loop itself never touches the disk or the
environment. The on-disk schema is byte-compatible with the TypeScript
original::

    {"threadId": "...", "messages": [...], "iter": 0}

so a checkpoint written by either implementation can be read by the other.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from llm import Message

# A thread id becomes a file name, so it may not carry a path or anything odd.
THREAD_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")

# Checkpoints land inside this example unless CHECKPOINT_DIR says otherwise.
DEFAULT_CHECKPOINT_DIR = Path(__file__).resolve().parent.parent / "checkpoints"


@dataclass
class Checkpoint:
    """One research thread's entire durable state."""

    thread_id: str
    messages: list[Message] = field(default_factory=list)
    iter: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Camel-cased on the way out — the TypeScript schema is the wire format."""
        return {"threadId": self.thread_id, "messages": self.messages, "iter": self.iter}

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Checkpoint:
        return cls(
            thread_id=raw["threadId"],
            messages=list(raw.get("messages", [])),
            iter=int(raw.get("iter", 0)),
        )


@dataclass(frozen=True)
class CheckpointStore:
    """One JSON file per thread, under ``directory``."""

    directory: Path

    @classmethod
    def from_env(cls) -> CheckpointStore:
        """Edge factory: ``CHECKPOINT_DIR``, or this example's own folder."""
        override = os.environ.get("CHECKPOINT_DIR")
        return cls(Path(override) if override else DEFAULT_CHECKPOINT_DIR)

    def path(self, thread_id: str) -> Path:
        if not THREAD_ID_PATTERN.fullmatch(thread_id):
            raise ValueError("thread id must be 1 to 64 characters of letters, digits, '_' or '-'")
        return self.directory / f"{thread_id}.json"

    def load(self, thread_id: str) -> Checkpoint:
        path = self.path(thread_id)
        if not path.exists():
            return Checkpoint(thread_id=thread_id)
        return Checkpoint.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def save(self, checkpoint: Checkpoint) -> None:
        path = self.path(checkpoint.thread_id)  # checked before the disk is touched
        self.directory.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(checkpoint.to_dict(), indent=2), encoding="utf-8")
