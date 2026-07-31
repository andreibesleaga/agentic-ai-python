"""The LLM seam (ch13 personal-agent) — the ONE place a model call happens.

The orchestrator depends on the :class:`Llm` protocol, never on Anthropic, so
`main.py` injects the real client and the tests inject a scripted one. Port of
`src/llm.ts`, keeping its content-block union, its model id, and its scripted
offline trace.

Content blocks are dataclasses rather than dicts because they cross a module
boundary in both directions, and because `dataclasses.asdict` renders them into
exactly the Anthropic wire shape — `{"type": "image", "source": {...}}` and all.

The offline-fallback invariant this seam guarantees:

- key present -> real Anthropic call;
- key absent -> the deterministic scripted two-turn trace;
- key present but the call raises -> the SAME deterministic trace. Never crash,
  never leak the provider error.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Protocol

from agent_types import ImageMime, Usage
from anthropic import AsyncAnthropic

# Mirrors the TypeScript default (`process.env.ANTHROPIC_MODEL ?? …`).
DEFAULT_MODEL = "claude-haiku-4-5"


def default_model(env: Mapping[str, str] | None = None) -> str:
    """Edge factory: the model id, from the environment."""
    source = env if env is not None else os.environ
    return source.get("ANTHROPIC_MODEL") or DEFAULT_MODEL


# ── content blocks — the Anthropic wire shape, as types ──────────────────────


@dataclass(frozen=True)
class TextBlock:
    text: str
    type: Literal["text"] = "text"


@dataclass(frozen=True)
class ToolUseBlock:
    id: str
    name: str
    input: dict[str, Any]
    type: Literal["tool_use"] = "tool_use"


@dataclass(frozen=True)
class ToolResultBlock:
    tool_use_id: str
    content: str
    is_error: bool = False
    type: Literal["tool_result"] = "tool_result"


@dataclass(frozen=True)
class ImageSource:
    media_type: ImageMime
    data: str
    type: Literal["base64"] = "base64"


@dataclass(frozen=True)
class ImageBlock:
    source: ImageSource
    type: Literal["image"] = "image"


ContentBlock = TextBlock | ToolUseBlock | ToolResultBlock | ImageBlock


@dataclass
class LlmMessage:
    role: Literal["user", "assistant"]
    content: list[ContentBlock]


@dataclass(frozen=True)
class LlmTool:
    """A tool offered to the model. `input_schema` is JSON Schema, as sent."""

    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class LlmCallArgs:
    model: str
    system: str
    messages: list[LlmMessage]
    tools: list[LlmTool]
    max_tokens: int


@dataclass(frozen=True)
class LlmCallResult:
    content: list[ContentBlock]
    stop_reason: str
    usage: Usage = field(default_factory=Usage)


class Llm(Protocol):
    async def call(self, args: LlmCallArgs) -> LlmCallResult: ...


# ── offline client — a deterministic two-turn scripted trace ─────────────────
#
# Turn 1 (no tool_result in history yet) -> emit a `tool_use` for
# read_text_file targeting whatever path the user named (default notes.md).
# Turn 2 (tool_result present) -> emit text quoting the tool result. That
# exercises the orchestrator's whole loop — tool dispatch, follow-up call,
# final answer — with no API key.

PATH_HINT = re.compile(r"[A-Za-z0-9_./-]+\.(?:md|txt|json|ya?ml|csv|log|ts|js|py)")

DEFAULT_OFFLINE_PATH = "notes.md"


def _latest_user_text(messages: list[LlmMessage]) -> str:
    for message in reversed(messages):
        if message.role != "user":
            continue
        texts = [b.text for b in message.content if isinstance(b, TextBlock)]
        if texts:
            return " ".join(texts)
    return ""


def _tool_results(message: LlmMessage | None) -> list[ToolResultBlock]:
    if message is None:
        return []
    return [b for b in message.content if isinstance(b, ToolResultBlock)]


class OfflineLlm:
    """Key-less client: a full tool-use round trip, zero network calls."""

    live = False

    def __init__(self) -> None:
        self._tool_use_count = 0

    async def call(self, args: LlmCallArgs) -> LlmCallResult:
        last = args.messages[-1] if args.messages else None
        user_text = _latest_user_text(args.messages)

        observations = _tool_results(last)
        if observations:
            return self._summarise(user_text, observations)
        return self._request_read(user_text)

    def _request_read(self, user_text: str) -> LlmCallResult:
        hint = PATH_HINT.search(user_text)
        self._tool_use_count += 1
        block = ToolUseBlock(
            id=f"offline-tool-{self._tool_use_count}",
            name="read_text_file",
            input={"path": hint.group(0) if hint else DEFAULT_OFFLINE_PATH},
        )
        return LlmCallResult(
            content=[block],
            stop_reason="tool_use",
            usage=Usage(input_tokens=32, output_tokens=16),
        )

    def _summarise(self, user_text: str, observations: list[ToolResultBlock]) -> LlmCallResult:
        observed = "\n".join(o.content for o in observations).strip()
        if observed:
            reply = f'[offline mode] You asked: "{user_text}". The file contains:\n{observed}'
        else:
            reply = f'[offline mode] You asked: "{user_text}". No file content was returned.'
        return LlmCallResult(
            content=[TextBlock(text=reply)],
            stop_reason="end_turn",
            usage=Usage(input_tokens=32, output_tokens=48),
        )


# ── real client — the Anthropic Messages API ─────────────────────────────────


def _to_wire_message(message: LlmMessage) -> dict[str, Any]:
    return {"role": message.role, "content": [asdict(block) for block in message.content]}


def _from_wire_block(block: Any) -> ContentBlock | None:
    """Keep the block kinds this agent understands; drop the rest."""
    if block.type == "text":
        return TextBlock(text=block.text)
    if block.type == "tool_use":
        return ToolUseBlock(id=block.id, name=block.name, input=dict(block.input or {}))
    return None


class AnthropicLlm:
    """The live client, with the offline trace as a safety net.

    If the provider raises for any reason — bad key, no network, rate limit —
    the run still completes deterministically instead of crashing.
    """

    live = True

    def __init__(self, api_key: str, client: Any | None = None) -> None:
        self._client = client if client is not None else AsyncAnthropic(api_key=api_key)
        self._fallback = OfflineLlm()

    async def call(self, args: LlmCallArgs) -> LlmCallResult:
        try:
            response = await self._client.messages.create(
                model=args.model,
                max_tokens=args.max_tokens,
                system=args.system,
                tools=[asdict(tool) for tool in args.tools],
                messages=[_to_wire_message(message) for message in args.messages],
            )
        except Exception:  # noqa: BLE001 - any provider failure degrades, never crashes
            return await self._fallback.call(args)
        return _to_result(response)


def _to_result(response: Any) -> LlmCallResult:
    blocks = [_from_wire_block(block) for block in response.content]
    return LlmCallResult(
        content=[block for block in blocks if block is not None],
        stop_reason=response.stop_reason or "end_turn",
        usage=Usage(
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        ),
    )


def make_llm(env: Mapping[str, str] | None = None) -> Llm:
    """Edge factory: the real client when `ANTHROPIC_API_KEY` is set, the
    deterministic one otherwise. This single branch is what lets identical
    orchestrator code run live or fully offline."""
    source = env if env is not None else os.environ
    api_key = source.get("ANTHROPIC_API_KEY")
    if api_key:
        return AnthropicLlm(api_key)
    return OfflineLlm()
