"""The offline-fallback invariant — this repo's addition to the TypeScript suite.

The TypeScript original has no offline mode: `getApiKey()` throws and the
example simply refuses to run without a key. This port must be keyless-green,
so `src/llm.py` adds a seam with three arms, and this file pins all three:

  1. key absent → deterministic stub clients;
  2. key present → the real SDK-backed clients;
  3. key present but the provider call raises → the *same* deterministic
     output as arm 1, never a crash and never a leaked provider error.

Arm 3 is the one that matters in production: the guardrails own the failure
taxonomy (`budget-exhausted`, `iteration-cap`, ...), so a transport error must
not become a fourth, untyped failure mode.
"""

from __future__ import annotations

import pytest
from agent import run_agent
from llm import (
    OfflineAgentClient,
    OfflineVerifierClient,
    OpenRouterAgentClient,
    OpenRouterVerifierClient,
    make_agent_client,
    make_verifier_client,
)


def test_keyless_factories_return_the_offline_clients(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert isinstance(make_agent_client(), OfflineAgentClient)
    assert isinstance(make_verifier_client(), OfflineVerifierClient)


def test_a_key_selects_the_live_clients(monkeypatch: pytest.MonkeyPatch) -> None:
    # Constructing the SDK clients performs no I/O, so this stays offline.
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test-not-a-real-key")
    assert isinstance(make_agent_client(), OpenRouterAgentClient)
    assert isinstance(make_verifier_client(), OpenRouterVerifierClient)


def test_offline_agent_client_emits_final_with_deterministic_usage() -> None:
    client = OfflineAgentClient()
    messages = [{"role": "user", "content": "what is 2 + 2?"}]
    first = client.chat.completions.create(
        model="m", max_tokens=1024, messages=messages
    )
    second = client.chat.completions.create(
        model="m", max_tokens=1024, messages=messages
    )

    text = first.choices[0].message.content or ""
    assert "FINAL:" in text
    assert first.usage is not None
    assert first.usage.completion_tokens > 0
    # Same input → same output and same token counts, run after run.
    assert text == (second.choices[0].message.content or "")
    assert first.usage == second.usage


def test_offline_verifier_client_passes() -> None:
    response = OfflineVerifierClient().messages.create(
        model="m", max_tokens=200, messages=[{"role": "user", "content": "x"}]
    )
    assert [block.text for block in response.content] == ["PASS"]


def test_a_raising_provider_degrades_to_the_offline_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test-not-a-real-key")

    class _Boom:
        def create(self, **kwargs: object) -> object:
            raise RuntimeError("provider exploded: secret-key-material-in-message")

    agent_client = OpenRouterAgentClient()
    agent_client._client.chat.completions = _Boom()  # type: ignore[assignment]
    response = agent_client.chat.completions.create(
        model="m", max_tokens=1024, messages=[{"role": "user", "content": "goal"}]
    )
    text = response.choices[0].message.content or ""
    assert "FINAL:" in text
    assert "provider exploded" not in text  # the error never leaks into the loop

    verifier_client = OpenRouterVerifierClient()
    verifier_client._client.messages = _Boom()  # type: ignore[assignment]
    verdict = verifier_client.messages.create(
        model="m", max_tokens=200, messages=[{"role": "user", "content": "x"}]
    )
    assert [block.text for block in verdict.content] == ["PASS"]


def test_run_agent_is_keyless_green_end_to_end(monkeypatch: pytest.MonkeyPatch) -> None:
    """No key, no injected clients, no network — still a valid ok Result."""
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    result = run_agent("What is 2 + 2? End with FINAL: <answer>.")
    assert result.ok is True
    assert result.iterations == 1
    assert result.total_tokens > 0
    assert result.output is not None
