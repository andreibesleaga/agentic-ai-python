"""Tests for the llm.py seam: MockLlm ordering/drain, make_llm selection, and
the pydantic structured-output boundary."""

from __future__ import annotations

import pytest
from llm import LlmRequest, MockLlm, OpenRouterLlm, make_llm, parse_json
from pydantic import BaseModel


def test_mock_llm_pops_replies_in_order() -> None:
    llm = MockLlm(["first", "second"])
    r1 = llm.complete(LlmRequest(system="s", user="u"))
    r2 = llm.complete(LlmRequest(system="s", user="u"))
    assert r1.text == "first"
    assert r2.text == "second"
    assert llm.live is False
    assert llm.remaining == 0


def test_mock_llm_raises_when_drained() -> None:
    llm = MockLlm(["only"])
    llm.complete(LlmRequest(system="s", user="u"))
    with pytest.raises(RuntimeError, match="drained"):
        llm.complete(LlmRequest(system="s", user="u"))


def test_mock_llm_usage_is_a_deterministic_char_estimate() -> None:
    llm = MockLlm(["hello"])
    req = LlmRequest(system="1234", user="5678")  # 8 chars -> ceil(8/4) = 2
    res = llm.complete(req)
    assert res.prompt_tokens == 2
    assert res.completion_tokens == 2  # "hello" = 5 chars -> ceil(5/4) = 2


def test_make_llm_selects_mock_without_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    llm = make_llm(["x"])
    assert isinstance(llm, MockLlm)
    assert llm.live is False


def test_make_llm_selects_openrouter_with_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    llm = make_llm(["x"])
    assert isinstance(llm, OpenRouterLlm)
    assert llm.live is True


class _Point(BaseModel):
    x: int
    y: int


def test_parse_json_accepts_valid_json() -> None:
    parsed = parse_json(_Point, '{"x":1,"y":2}')
    assert parsed.ok
    assert parsed.value.x == 1
    assert parsed.value.y == 2


def test_parse_json_rejects_invalid_json_with_typed_error() -> None:
    parsed = parse_json(_Point, "not json at all")
    assert not parsed.ok
    assert "invalid JSON" in parsed.error


def test_parse_json_rejects_schema_mismatch_with_typed_error() -> None:
    parsed = parse_json(_Point, '{"x":"nope","y":2}')
    assert not parsed.ok
    assert "schema mismatch" in parsed.error


def test_parse_json_strips_markdown_fence() -> None:
    parsed = parse_json(_Point, '```json\n{"x":3,"y":4}\n```')
    assert parsed.ok
    assert parsed.value.x == 3
