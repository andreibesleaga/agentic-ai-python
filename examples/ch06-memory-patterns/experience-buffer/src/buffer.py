"""Ch6 §6.7 - the Experience Buffer: SumTree prioritized replay + JSON persistence.

Teaching point: four memory primitives fit in ~130 lines - episodic capture (a
validated `Experience` record), prioritized replay (a `SumTree` giving O(log N)
priority-weighted sampling), reflection augmentation (the optional `reflection`
field), and durable persistence (a JSON file rewritten after every mutation and
reloaded on construction, so an agent's reflections survive a restart).

Implements the §6.7 manuscript snippet verbatim, including the empty-buffer
guard in `SumTree.sample` (`if self.total() == 0: return -1`) that the listing
already specifies.

Records are validated with pydantic instead of the TypeScript original's zod:
same "parse at the boundary, raise on a malformed record" contract, and pydantic
is already a root dependency of this repo.

Ch7's `validation-reasoning-loop` vendors a byte-identical copy of this module
as its own `src/buffer.py` - a deliberate copy rather than a shared package, so
each example stays self-contained. That mirrors what the TypeScript companion
does with `buffer.ts`. Never import across examples; copy, and say so.

Sampling is the only random element in the module. The RNG is injectable
(`rng=`) so demos and tests seed it and stay reproducible; there is no bare
`random.*` call in the logic.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

# One module-level Random instance is the default source of sampling noise.
# Callers that need reproducibility pass their own seeded `random.Random`.
_DEFAULT_RNG = random.Random()


# 1. Schema for a single experience record.
class Experience(BaseModel):
    id: str
    state: dict[str, Any]
    action: str
    reward: float
    outcome: Literal["success", "failure"]
    reflection: str | None = None
    priority: float = Field(ge=0)
    ts: int


# 2. Minimal SumTree for O(log N) priority-weighted sampling.
#    Total nodes = 2*capacity - 1; leaves are nodes[capacity-1 ... 2*capacity-2].
class SumTree:
    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        self._nodes: list[float] = [0.0] * (2 * capacity - 1)

    def update(self, leaf: int, value: float) -> None:
        idx = leaf + self.capacity - 1
        delta = value - self._nodes[idx]
        self._nodes[idx] = value
        while idx > 0:
            idx = (idx - 1) >> 1
            self._nodes[idx] += delta

    def total(self) -> float:
        return self._nodes[0]

    def sample(self, target: float) -> int:
        if self.total() == 0:
            return -1
        idx = 0
        while idx < self.capacity - 1:
            left = 2 * idx + 1
            right = left + 1
            if target <= self._nodes[left]:
                idx = left
            else:
                target -= self._nodes[left]
                idx = right
        return idx - (self.capacity - 1)


# 3. The buffer: persistence + prioritized replay + reflection-augmented entries.
class ExperienceBuffer:
    def __init__(
        self,
        capacity: int,
        path: str | Path = "buffer.json",
        rng: random.Random | None = None,
    ) -> None:
        self.capacity = capacity
        self._path = Path(path)
        self._rng = rng if rng is not None else _DEFAULT_RNG
        self._items: list[Experience | None] = [None] * capacity
        self._tree = SumTree(capacity)
        self._load()

    def add(self, e: Experience | dict[str, Any]) -> None:
        """Validate, write into a free (or evicted) slot, re-weight, persist."""
        parsed = Experience.model_validate(e)
        free = next((i for i, x in enumerate(self._items) if x is None), -1)
        slot = free if free >= 0 else self._lowest_priority_index()
        self._items[slot] = parsed
        self._tree.update(slot, parsed.priority)
        self._persist()

    def sample(self, k: int) -> list[Experience]:
        """Stratified priority-weighted sampling: split the total priority mass
        into k segments and draw one target inside each."""
        out: list[Experience] = []
        total = self._tree.total()
        # The `k <= 0` half of this guard is Python-only: TypeScript's `total / 0`
        # is Infinity and harmlessly skips the loop, Python raises.
        if total == 0 or k <= 0:
            return out
        seg = total / k
        for i in range(k):
            target = seg * i + self._rng.random() * seg
            slot = self._tree.sample(target)
            item = self._items[slot] if slot >= 0 else None
            if item is not None:
                out.append(item)
        return out

    def update_priority(self, id: str, priority: float) -> None:
        slot = next((i for i, x in enumerate(self._items) if x is not None and x.id == id), -1)
        if slot < 0:
            return
        current = self._items[slot]
        assert current is not None  # narrowed by the lookup above
        self._items[slot] = current.model_copy(update={"priority": priority})
        self._tree.update(slot, priority)
        self._persist()

    def size(self) -> int:
        return sum(1 for x in self._items if x is not None)

    def list(self) -> list[Experience]:
        return [x for x in self._items if x is not None]

    def _lowest_priority_index(self) -> int:
        min_priority = float("inf")
        idx = 0
        for i, it in enumerate(self._items):
            if it is not None and it.priority < min_priority:
                min_priority = it.priority
                idx = i
        return idx

    def _persist(self) -> None:
        # `exclude_none` keeps the on-disk shape identical to the TypeScript
        # original, where an absent `reflection` is simply omitted by JSON.stringify.
        payload = [None if it is None else it.model_dump(exclude_none=True) for it in self._items]
        self._path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _load(self) -> None:
        if not self._path.exists():
            return
        arr = json.loads(self._path.read_text(encoding="utf-8"))
        for i, it in enumerate(arr):
            if i >= self.capacity:
                continue
            if it is None:
                self._items[i] = None
                continue
            parsed = Experience.model_validate(it)
            self._items[i] = parsed
            self._tree.update(i, parsed.priority)
