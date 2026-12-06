"""The LLM seam. No TypeScript counterpart - the TS suite mocks the Vercel AI
SDK away, which is exactly the code this port has to own instead. These tests
are where the offline-fallback invariant is pinned down.
"""

from __future__ import annotations

import pytest
from llm import (
    ATTRIBUTION_HEADERS,
    DEFAULT_MODEL,
    OPENROUTER_BASE_URL,
    OfflineLlm,
    OpenRouterLlm,
    make_llm,
    model_name,
)


@pytest.fixture(autouse=True)
def _no_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    """Offline by default, even on a developer machine with real keys exported."""
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_MODEL", raising=False)


def test_make_llm_is_offline_without_a_key() -> None:
    llm = make_llm()
    assert isinstance(llm, OfflineLlm)
    assert llm.live is False


def test_offline_llm_always_declines_to_answer() -> None:
    assert OfflineLlm().complete("system", "user") is None


def test_make_llm_goes_live_with_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-not-used")
    llm = make_llm()
    assert isinstance(llm, OpenRouterLlm)
    assert llm.live is True


def test_model_defaults_to_the_typescript_model_and_is_overridable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert model_name() == DEFAULT_MODEL == "openrouter/auto"
    monkeypatch.setenv("OPENROUTER_MODEL", "~google/gemini-flash-latest")
    assert model_name() == "~google/gemini-flash-latest"


def test_live_client_is_pointed_at_openrouter_with_the_typescript_headers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-not-used")
    client = OpenRouterLlm()._client
    assert str(client.base_url).rstrip("/") == OPENROUTER_BASE_URL
    assert client.default_headers["X-Title"] == ATTRIBUTION_HEADERS["X-Title"]


def test_a_failing_live_call_returns_none_instead_of_raising(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Key present but the call explodes -> the same `None` the keyless seam
    returns, so every caller degrades to its deterministic path. No network
    here: the client is replaced with one that always raises."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-not-used")
    llm = OpenRouterLlm()

    class Boom:
        class chat:  # noqa: N801 - mirrors the SDK's attribute shape
            class completions:  # noqa: N801
                @staticmethod
                def create(**_kwargs: object) -> object:
                    raise RuntimeError("provider is down")

    llm._client = Boom()  # type: ignore[assignment]
    assert llm.complete("system", "user") is None


def test_an_empty_completion_is_treated_as_no_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-not-used")
    llm = OpenRouterLlm()

    class Blank:
        class chat:  # noqa: N801 - mirrors the SDK's attribute shape
            class completions:  # noqa: N801
                @staticmethod
                def create(**_kwargs: object) -> object:
                    message = type("Message", (), {"content": "   "})()
                    choice = type("Choice", (), {"message": message})()
                    return type("Response", (), {"choices": [choice]})()

    llm._client = Blank()  # type: ignore[assignment]
    assert llm.complete("system", "user") is None
