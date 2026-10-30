"""The LLM seam and the agent primitive (ports the "LLM seam" block of the
TypeScript `tests/metrics.test.ts`): MockLlm ordering, its usage estimate and
drain error, and `agent.ask`'s one retry on a schema-invalid reply."""

from __future__ import annotations

import asyncio

import pytest
from agent import make_agent
from llm import LlmRequest, MockLlm, estimate_tokens
from pydantic import BaseModel


class N(BaseModel):
    n: float


def test_mock_llm_consumes_its_script_in_order_and_estimates_usage_as_ceil_chars_over_4() -> None:
    llm = MockLlm(["hello", "world!!"])
    a = asyncio.run(llm.complete(LlmRequest(system="ab", user="cd")))
    assert a.text == "hello"
    assert a.usage.completion_tokens == estimate_tokens("hello") == 2  # ceil(5/4)
    assert a.usage.prompt_tokens == estimate_tokens("abcd") == 1  # ceil(4/4)
    b = asyncio.run(llm.complete(LlmRequest(system="", user="")))
    assert b.text == "world!!"


def test_mock_llm_raises_a_clear_error_when_the_script_is_drained() -> None:
    llm = MockLlm([])
    with pytest.raises(RuntimeError, match="drained"):
        asyncio.run(llm.complete(LlmRequest(system="", user="")))
    assert llm.live is False


def test_agent_ask_retries_once_on_a_schema_invalid_reply_then_succeeds() -> None:
    llm = MockLlm(['{"n":"not-a-number"}', '{"n":42}'])
    agent = make_agent("t", "system", llm)
    result = asyncio.run(agent.ask("go", N))
    assert result.value.n == 42
    assert result.calls == 2


def test_agent_ask_raises_after_two_unparseable_replies() -> None:
    llm = MockLlm(["not json", "still not json"])
    agent = make_agent("t", "system", llm)
    with pytest.raises(RuntimeError, match="twice"):
        asyncio.run(agent.ask("go", N))
