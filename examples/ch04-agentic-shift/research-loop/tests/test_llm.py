"""Unit tests for src/llm.py — the Anthropic seam.

This module has no counterpart in the TypeScript original (which constructs
`new Anthropic()` at import time and fails without a key). It exists to hold
the repo-wide offline-fallback invariant, so it gets its own tests:

    key absent                      -> deterministic scripted loop
    key present, call raises        -> the SAME deterministic loop
    key present, call succeeds      -> the real response, untouched
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from anthropic.types import TextBlock
from checkpoint import CheckpointStore
from llm import (
    DEFAULT_MODEL,
    OFFLINE_ANSWER,
    Message,
    OfflineAnthropic,
    SafeAnthropic,
    ScriptedAnthropic,
    ToolSchema,
    content_blocks,
    make_client,
    model_id,
    text_message,
)
from loop import LoopConfig, run_loop

CONFIG = LoopConfig(model=DEFAULT_MODEL)


class BoomMessages:
    """A provider that is always down."""

    async def create(
        self,
        *,
        model: str,
        max_tokens: int,
        messages: list[Message],
        tools: list[ToolSchema] | None = None,
    ) -> Any:
        raise RuntimeError("provider is down")


class BoomClient:
    def __init__(self) -> None:
        self.messages = BoomMessages()


class OkMessages:
    """A provider that always answers."""

    def __init__(self) -> None:
        self.calls = 0

    async def create(
        self,
        *,
        model: str,
        max_tokens: int,
        messages: list[Message],
        tools: list[ToolSchema] | None = None,
    ) -> Any:
        self.calls += 1
        return text_message("real answer")


class OkClient:
    def __init__(self) -> None:
        self.messages = OkMessages()


@pytest.fixture
def store(tmp_path: Path) -> CheckpointStore:
    return CheckpointStore(tmp_path)


@pytest.fixture(autouse=True)
def no_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    """The edge factories read the environment, so pin it to "unset"."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    monkeypatch.delenv("MODEL", raising=False)


# ── model selection ───────────────────────────────────────────────────────────


def test_model_id_defaults_to_the_typescript_default() -> None:
    assert model_id() == DEFAULT_MODEL == "claude-sonnet-4-6"


def test_model_env_var_overrides_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODEL", "claude-haiku-4-5")
    assert LoopConfig.from_env().model == "claude-haiku-4-5"


def test_anthropic_model_env_var_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODEL", "claude-haiku-4-5")
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-opus-4-6")
    assert LoopConfig.from_env().model == "claude-opus-4-6"


# ── client selection ──────────────────────────────────────────────────────────


def test_make_client_returns_the_offline_client_without_a_key() -> None:
    assert isinstance(make_client(), OfflineAnthropic)


def test_make_client_returns_the_real_client_with_a_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-not-a-real-key")
    client = make_client()
    assert isinstance(client, SafeAnthropic)
    assert client.live is True


# ── the offline-fallback invariant ────────────────────────────────────────────


def test_keyless_run_completes_the_full_react_path(store: CheckpointStore) -> None:
    # Exactly what main.py builds when no key is set.
    answer = asyncio.run(
        run_loop("t-offline", "Any question", client=make_client(), store=store, config=CONFIG)
    )

    assert answer == OFFLINE_ANSWER
    checkpoint = store.load("t-offline")
    # Thought -> Act -> Observe really happened: one iteration, one tool_result.
    assert checkpoint.iter == 1
    assert any(
        isinstance(m["content"], list)
        and any(b.get("type") == "tool_result" for b in m["content"])
        for m in checkpoint.messages
    )


def test_a_failing_provider_falls_back_to_the_deterministic_loop(store: CheckpointStore) -> None:
    client = SafeAnthropic(client=BoomClient())
    answer = asyncio.run(
        run_loop("t-boom", "Any question", client=client, store=store, config=CONFIG)
    )

    assert answer == OFFLINE_ANSWER
    assert store.load("t-boom").iter == 1


def test_a_healthy_provider_response_is_returned_untouched(store: CheckpointStore) -> None:
    real = OkClient()
    answer = asyncio.run(
        run_loop(
            "t-real",
            "Any question",
            client=SafeAnthropic(client=real),
            store=store,
            config=CONFIG,
        )
    )

    assert answer == "real answer"
    assert real.messages.calls == 1


# ── scripted client + response normalisation ──────────────────────────────────


def test_scripted_client_raises_once_its_script_is_drained() -> None:
    client = ScriptedAnthropic([])
    with pytest.raises(RuntimeError, match="no more responses queued"):
        asyncio.run(client.messages.create(model="m", max_tokens=1, messages=[]))


def test_scripted_client_records_every_call() -> None:
    client = ScriptedAnthropic([text_message("one"), text_message("two")])
    asyncio.run(client.messages.create(model="m", max_tokens=1, messages=[]))
    asyncio.run(client.messages.create(model="m", max_tokens=2, messages=[]))
    assert [call.max_tokens for call in client.messages.calls] == [1, 2]


def test_content_blocks_passes_dicts_through() -> None:
    assert content_blocks(text_message("hello")) == [{"type": "text", "text": "hello"}]


def test_content_blocks_flattens_real_sdk_blocks() -> None:
    class Response:
        content = [TextBlock(type="text", text="hello", citations=None)]

    assert content_blocks(Response()) == [{"type": "text", "text": "hello"}]
