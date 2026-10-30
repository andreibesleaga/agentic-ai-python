"""Port of the TypeScript `src/propose.test.ts` (the `updates` branch), case for case.

The LLM-backed proposer's offline fallback must be stateful for the whole run:
one scripted proposer per `make_llm_proposer()` instance, so the loop sees
invalid -> low-score -> valid and converges in 3 iterations (inside the default
cap of 5), whether no key is set or a key is set but the provider rejects the
call (e.g. a retired model ID). No test touches the network: `httpx.AsyncClient.post`
is stubbed in every case.
"""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from buffer import ExperienceBuffer
from loop import LoopContext, LoopResult, run_reasoning_loop
from propose import Proposer, make_llm_proposer
from tools import REQUIRED_TOOLS, dispatch

FIXED_NOW = 1_700_000_000_000


def run(propose: Proposer, directory: Path) -> LoopResult:
    directory.mkdir(parents=True, exist_ok=True)
    buffer = ExperienceBuffer(32, directory / "b.json", rng=random.Random(11))
    return asyncio.run(
        run_reasoning_loop(
            "test goal",
            LoopContext(
                propose=propose,
                dispatch=dispatch,
                buffer=buffer,
                required=list(REQUIRED_TOOLS),
                now=lambda: FIXED_NOW,
            ),
        )
    )


def stub_post(monkeypatch: pytest.MonkeyPatch, respond: Callable[[], httpx.Response]) -> list[str]:
    """Replace the provider call; return the list of URLs it was called with."""
    calls: list[str] = []

    async def post(self: httpx.AsyncClient, url: str, *args: Any, **kwargs: Any) -> httpx.Response:
        calls.append(url)
        return respond()

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    return calls


@pytest.fixture(autouse=True)
def _no_ambient_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_MODEL", raising=False)


def test_no_key_converges_in_3_iterations_without_a_network_call(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def refuse() -> httpx.Response:
        raise AssertionError("network must not be used without a key")

    calls = stub_post(monkeypatch, refuse)
    result = run(make_llm_proposer(), tmp_path)
    assert result.ok is True
    assert result.iterations == 3
    assert calls == []


def test_key_and_retired_model_404_falls_back_statefully_and_converges_in_3(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls = stub_post(
        monkeypatch, lambda: httpx.Response(404, json={"error": {"message": "model not found"}})
    )
    result = run(make_llm_proposer(api_key="fake", model="retired/model"), tmp_path)
    assert result.ok is True
    assert result.iterations == 3
    assert len(calls) == 3  # one live attempt per proposal, each one rejected


def test_key_and_unparseable_reply_or_network_error_fall_back_the_same_way(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    stub_post(
        monkeypatch,
        lambda: httpx.Response(200, json={"choices": [{"message": {"content": "not json"}}]}),
    )
    garbled = run(make_llm_proposer(api_key="fake", model="some/model"), tmp_path / "garbled")
    assert garbled.ok is True
    assert garbled.iterations == 3

    def offline() -> httpx.Response:
        raise httpx.ConnectError("fetch failed")

    stub_post(monkeypatch, offline)
    unreachable = run(make_llm_proposer(api_key="fake", model="some/model"), tmp_path / "offline")
    assert unreachable.ok is True
    assert unreachable.iterations == 3


def test_each_proposer_instance_is_a_fresh_run(tmp_path: Path) -> None:
    first = run(make_llm_proposer(), tmp_path / "first")
    second = run(make_llm_proposer(), tmp_path / "second")
    assert first.iterations == 3
    assert second.iterations == 3
