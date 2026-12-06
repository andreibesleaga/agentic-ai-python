"""The offline-fallback invariant — the three arms, proven with no key, no
network and no monkeypatching (the network call is a constructor argument).

The TypeScript original has no unit test for `llm.ts`; `src/test.ts` asserts the
offline arm indirectly, from the artifact text. These cases are the Python
addition the repo's LLM-seam convention requires.
"""

from __future__ import annotations

import pytest
from llm import (
    DEFAULT_MODEL,
    InventoryFacts,
    build_prompt,
    summarize_inventory,
    template_summary,
)

FACTS: InventoryFacts = {"productId": "SKU-42", "inStock": 42, "leadTimeDays": 3}
FALLBACK = "Stock for SKU-42: 42 units, 3-day lead time."


def test_template_summary_is_the_typescript_string() -> None:
    assert template_summary(FACTS) == FALLBACK


def test_no_key_returns_the_template(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert summarize_inventory(FACTS) == FALLBACK


def test_key_present_returns_the_model_text() -> None:
    def complete(api_key: str, model: str, prompt: str) -> str:
        assert api_key == "test-key"
        assert model == DEFAULT_MODEL
        assert prompt == build_prompt(FACTS)
        return "  42 units of SKU-42 are on hand, shipping in 3 days.  "

    text = summarize_inventory(FACTS, api_key="test-key", complete=complete)
    assert text == "42 units of SKU-42 are on hand, shipping in 3 days."


def test_key_present_but_call_raises_returns_the_same_template() -> None:
    def exploding(api_key: str, model: str, prompt: str) -> str:
        raise RuntimeError("openrouter is down")

    assert summarize_inventory(FACTS, api_key="test-key", complete=exploding) == FALLBACK


def test_empty_model_text_returns_the_template() -> None:
    def blank(api_key: str, model: str, prompt: str) -> str:
        return "   "

    assert summarize_inventory(FACTS, api_key="test-key", complete=blank) == FALLBACK


def test_model_override_is_honoured() -> None:
    seen: list[str] = []

    def complete(api_key: str, model: str, prompt: str) -> str:
        seen.append(model)
        return "ok"

    summarize_inventory(FACTS, api_key="k", model="~openai/gpt-mini-latest", complete=complete)
    assert seen == ["~openai/gpt-mini-latest"]


def test_model_defaults_to_the_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct")
    seen: list[str] = []

    def complete(api_key: str, model: str, prompt: str) -> str:
        seen.append(model)
        return "ok"

    summarize_inventory(FACTS, api_key="k", complete=complete)
    assert seen == ["meta-llama/llama-3.3-70b-instruct"]
