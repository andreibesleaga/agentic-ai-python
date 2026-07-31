"""The LLM seam: the offline script, the wire format, and the three-way
offline-fallback invariant.

    key absent                  -> the deterministic scripted trace
    key present                 -> the real Anthropic call
    key present but it raises   -> the SAME deterministic trace

The third line is the one that matters: a book example must never crash on a
rate limit or a typo'd key, and it must never leak the provider's error text.
"""

from __future__ import annotations

import asyncio
from dataclasses import asdict
from typing import Any

import pytest
from agent_types import Usage
from llm import (
    DEFAULT_MODEL,
    AnthropicLlm,
    ImageBlock,
    ImageSource,
    LlmCallArgs,
    LlmMessage,
    LlmTool,
    OfflineLlm,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    default_model,
    make_llm,
)

TOOL = LlmTool(name="read_text_file", description="d", input_schema={"type": "object"})


def call(client: Any, messages: list[LlmMessage]) -> Any:
    args = LlmCallArgs(
        model="test-model", system="s", messages=messages, tools=[TOOL], max_tokens=1024
    )
    return asyncio.run(client.call(args))


def user(text: str) -> LlmMessage:
    return LlmMessage(role="user", content=[TextBlock(text=text)])


# ── the offline script ───────────────────────────────────────────────────────


def test_turn_one_asks_to_read_the_file_the_user_named() -> None:
    result = call(OfflineLlm(), [user("what's in report.txt?")])

    assert result.stop_reason == "tool_use"
    assert len(result.content) == 1
    block = result.content[0]
    assert isinstance(block, ToolUseBlock)
    assert block.name == "read_text_file"
    assert block.input == {"path": "report.txt"}
    assert result.usage == Usage(input_tokens=32, output_tokens=16)


def test_turn_one_falls_back_to_notes_md_when_no_path_is_mentioned() -> None:
    result = call(OfflineLlm(), [user("hello there")])
    assert result.content[0].input == {"path": "notes.md"}


def test_tool_use_ids_are_unique_within_one_client() -> None:
    client = OfflineLlm()
    first = call(client, [user("read a.md")]).content[0]
    second = call(client, [user("read b.md")]).content[0]
    assert (first.id, second.id) == ("offline-tool-1", "offline-tool-2")


def test_turn_two_quotes_the_tool_result() -> None:
    messages = [
        user("what's in notes.md?"),
        LlmMessage(role="user", content=[ToolResultBlock(tool_use_id="t1", content="buy milk")]),
    ]

    result = call(OfflineLlm(), messages)

    assert result.stop_reason == "end_turn"
    assert result.content[0].text == (
        '[offline mode] You asked: "what\'s in notes.md?". The file contains:\nbuy milk'
    )
    assert result.usage == Usage(input_tokens=32, output_tokens=48)


def test_turn_two_says_so_when_the_tool_returned_nothing() -> None:
    messages = [
        user("what's in notes.md?"),
        LlmMessage(role="user", content=[ToolResultBlock(tool_use_id="t1", content="  ")]),
    ]
    assert "No file content was returned." in call(OfflineLlm(), messages).content[0].text


# ── the wire format ──────────────────────────────────────────────────────────


def test_content_blocks_serialise_to_the_anthropic_wire_shape() -> None:
    image = ImageBlock(source=ImageSource(media_type="image/png", data="AAAA"))
    assert asdict(image) == {
        "type": "image",
        "source": {"type": "base64", "media_type": "image/png", "data": "AAAA"},
    }
    assert asdict(TextBlock(text="hi")) == {"type": "text", "text": "hi"}
    assert asdict(ToolResultBlock(tool_use_id="t1", content="c", is_error=True)) == {
        "type": "tool_result",
        "tool_use_id": "t1",
        "content": "c",
        "is_error": True,
    }
    assert asdict(TOOL) == {
        "name": "read_text_file",
        "description": "d",
        "input_schema": {"type": "object"},
    }


# ── the three-way invariant ──────────────────────────────────────────────────


class FakeBlock:
    def __init__(self, **fields: Any) -> None:
        self.__dict__.update(fields)


class FakeMessages:
    """Records the request, then answers — or explodes on demand."""

    def __init__(self, response: Any = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.requests: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> Any:
        self.requests.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


class FakeAnthropic:
    def __init__(self, messages: FakeMessages) -> None:
        self.messages = messages


def anthropic_response() -> Any:
    return FakeBlock(
        content=[
            FakeBlock(type="text", text="hello"),
            FakeBlock(type="thinking", thinking="ignored"),
            FakeBlock(type="tool_use", id="t1", name="read_text_file", input={"path": "a.md"}),
        ],
        stop_reason="tool_use",
        usage=FakeBlock(input_tokens=11, output_tokens=22),
    )


def test_a_live_call_is_translated_in_both_directions() -> None:
    messages = FakeMessages(response=anthropic_response())
    client = AnthropicLlm("sk-test", client=FakeAnthropic(messages))

    result = call(client, [user("read a.md")])

    request = messages.requests[0]
    assert request["model"] == "test-model"
    assert request["max_tokens"] == 1024
    assert request["system"] == "s"
    assert request["messages"] == [
        {"role": "user", "content": [{"type": "text", "text": "read a.md"}]}
    ]
    assert request["tools"][0]["name"] == "read_text_file"

    assert result.stop_reason == "tool_use"
    assert result.usage == Usage(input_tokens=11, output_tokens=22)
    # The unknown "thinking" block is dropped; the two we understand survive.
    assert [type(b) for b in result.content] == [TextBlock, ToolUseBlock]
    assert result.content[1].input == {"path": "a.md"}


def test_a_provider_failure_degrades_to_the_offline_script() -> None:
    messages = FakeMessages(error=RuntimeError("rate limited: key sk-secret-123"))
    client = AnthropicLlm("sk-test", client=FakeAnthropic(messages))

    result = call(client, [user("what's in notes.md?")])

    assert result.stop_reason == "tool_use"
    assert result.content[0].name == "read_text_file"
    # The provider's error text never reaches the user.
    assert "rate limited" not in str(result)
    assert "sk-secret" not in str(result)


def test_make_llm_picks_the_offline_client_without_a_key() -> None:
    assert isinstance(make_llm({}), OfflineLlm)
    assert isinstance(make_llm({"ANTHROPIC_API_KEY": ""}), OfflineLlm)


def test_make_llm_picks_the_real_client_with_a_key() -> None:
    client = make_llm({"ANTHROPIC_API_KEY": "sk-test"})
    assert isinstance(client, AnthropicLlm)
    assert client.live is True


@pytest.mark.parametrize(
    ("env", "expected"),
    [({}, DEFAULT_MODEL), ({"ANTHROPIC_MODEL": "claude-opus-4-1"}, "claude-opus-4-1")],
)
def test_the_model_id_mirrors_the_typescript_default(env: dict, expected: str) -> None:
    assert DEFAULT_MODEL == "claude-haiku-4-5"
    assert default_model(env) == expected
