"""The Anthropic seam (ch04 research-loop) - the ONE place a model call happens.

The loop never constructs a client: the edge (`main.py`, or a test) builds one
and passes it in. Three implementations share the exact SDK slice the loop
uses - ``client.messages.create(...)``:

- :class:`SafeAnthropic` - the real ``anthropic.AsyncAnthropic`` client, used
  when ``ANTHROPIC_API_KEY`` is set.
- :class:`OfflineAnthropic` - a deterministic stand-in that drives the agent
  through a full Thought -> Act -> Observe -> Answer trace, with no network.
- :class:`ScriptedAnthropic` - a strict, ordered response queue; the fake the
  tests inject (the Python twin of ``mockClient([...])`` in TypeScript).

The offline-fallback invariant this seam guarantees:

- key present -> real Anthropic call;
- key absent -> the deterministic scripted loop;
- key present but the call raises -> the SAME deterministic loop. Never crash,
  never leak the provider error.

This module has no TypeScript counterpart: `loop.ts` constructs
``new Anthropic()`` at import time and simply fails without a key. The Python
port needs the seam so the example (and its whole test suite) runs keyless.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Protocol

# Anthropic wire-format aliases. This is the provider's schema, not ours - it
# stays plain dicts so a checkpoint is plain JSON.
Message = dict[str, Any]
Block = dict[str, Any]
ToolSchema = dict[str, Any]

# Mirrors the TypeScript default (`process.env.MODEL ?? "claude-sonnet-4-6"`).
DEFAULT_MODEL = "claude-sonnet-4-6"


def model_id() -> str:
    """Edge factory: the model id, from the environment. The loop never calls it."""
    return os.environ.get("ANTHROPIC_MODEL") or os.environ.get("MODEL") or DEFAULT_MODEL


class MessagesLike(Protocol):
    """``client.messages`` — the only namespace this example calls into."""

    async def create(
        self,
        *,
        model: str,
        max_tokens: int,
        messages: list[Message],
        tools: list[ToolSchema] | None = None,
    ) -> Any: ...


class AnthropicLike(Protocol):
    """The only slice of the Anthropic SDK this example touches."""

    @property
    def messages(self) -> MessagesLike: ...


@dataclass(frozen=True)
class ModelCall:
    """A recorded request — so tests can assert on what the loop actually sent."""

    model: str
    max_tokens: int
    messages: list[Message]
    tools: list[ToolSchema] | None


# ── canned responses ──────────────────────────────────────────────────────────


def text_message(text: str, *, model: str = DEFAULT_MODEL) -> dict[str, Any]:
    """A canned `messages.create` response carrying a single text block."""
    return {
        "id": "msg_scripted",
        "type": "message",
        "role": "assistant",
        "content": [{"type": "text", "text": text}],
        "model": model,
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 5},
    }


def tool_use_message(tool_use_id: str, query: str, *, model: str = DEFAULT_MODEL) -> dict[str, Any]:
    """A canned response carrying a single `web_search` tool_use block."""
    return {
        "id": "msg_scripted",
        "type": "message",
        "role": "assistant",
        "content": [
            {
                "type": "tool_use",
                "id": tool_use_id,
                "name": "web_search",
                "input": {"query": query},
            }
        ],
        "model": model,
        "stop_reason": "tool_use",
        "stop_sequence": None,
        "usage": {"input_tokens": 20, "output_tokens": 10},
    }


def content_blocks(response: Any) -> list[Block]:
    """Normalise a `messages.create` response into plain JSON-safe dicts.

    The real SDK returns pydantic block objects; the scripted clients return
    dicts. Everything the loop stores ends up in a JSON checkpoint, so blocks
    are flattened once — here — and the rest of the code only ever sees dicts.
    """
    raw = response["content"] if isinstance(response, dict) else response.content
    return [
        dict(block) if isinstance(block, dict) else block.model_dump(mode="json", exclude_none=True)
        for block in raw
    ]


# ── clients ───────────────────────────────────────────────────────────────────


class ScriptedMessages:
    """Ordered queue of canned responses; records every call.

    A drained queue raises loudly — a test that runs off the end of its script
    should never fail silently.
    """

    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self._queue = list(responses)
        self.calls: list[ModelCall] = []

    async def create(
        self,
        *,
        model: str,
        max_tokens: int,
        messages: list[Message],
        tools: list[ToolSchema] | None = None,
    ) -> Any:
        self.calls.append(ModelCall(model, max_tokens, messages, tools))
        if not self._queue:
            raise RuntimeError("ScriptedAnthropic: no more responses queued")
        return self._queue.pop(0)


class ScriptedAnthropic:
    """Test fake, shaped exactly like the SDK slice the loop uses."""

    live = False

    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self.messages = ScriptedMessages(responses)


# The offline trace: one search, then an answer that cites it.
OFFLINE_QUERY = "EU AI Act GPAI enforcement timeline"
OFFLINE_ANSWER = (
    "[offline] Based on the search result above, the GPAI obligations phase in "
    "on a staged timeline. This is a deterministic stand-in answer: set "
    "ANTHROPIC_API_KEY to get a real one."
)


class OfflineMessages:
    """First turn asks for `web_search`, every turn after answers.

    So the full Thought -> Act -> Observe -> Answer path runs offline and the
    loop always terminates — this script can never run dry.
    """

    def __init__(self) -> None:
        self.turns = 0

    async def create(
        self,
        *,
        model: str,
        max_tokens: int,
        messages: list[Message],
        tools: list[ToolSchema] | None = None,
    ) -> Any:
        self.turns += 1
        if self.turns == 1:
            return tool_use_message("toolu_offline_1", OFFLINE_QUERY, model=model)
        return text_message(OFFLINE_ANSWER, model=model)


class OfflineAnthropic:
    """Key-less client: a deterministic ReAct trace, zero network calls."""

    live = False

    def __init__(self) -> None:
        self.messages = OfflineMessages()


class SafeMessages:
    """The real call, with the offline script as a safety net.

    If the provider raises for any reason — bad key, no network, rate limit —
    the loop still completes deterministically instead of crashing.
    """

    def __init__(self, real: Any, fallback: OfflineMessages) -> None:
        self._real = real
        self._fallback = fallback

    async def create(
        self,
        *,
        model: str,
        max_tokens: int,
        messages: list[Message],
        tools: list[ToolSchema] | None = None,
    ) -> Any:
        if self._real is None:
            return await self._fallback.create(
                model=model, max_tokens=max_tokens, messages=messages, tools=tools
            )
        try:
            return await self._call_real(model, max_tokens, messages, tools)
        except Exception:  # noqa: BLE001 - any provider failure degrades, never crashes
            return await self._fallback.create(
                model=model, max_tokens=max_tokens, messages=messages, tools=tools
            )

    async def _call_real(
        self,
        model: str,
        max_tokens: int,
        messages: list[Message],
        tools: list[ToolSchema] | None,
    ) -> Any:
        # The SDK wants `tools` omitted entirely, not passed as None.
        if tools is None:
            return await self._real.messages.create(
                model=model, max_tokens=max_tokens, messages=messages
            )
        return await self._real.messages.create(
            model=model, max_tokens=max_tokens, messages=messages, tools=tools
        )


def _real_client() -> Any:
    """The real SDK client, or None when it cannot be built (no credentials).

    The SDK client class is imported here, not at module scope: loading it
    costs seconds, and the offline path never needs it. Same shape as the ch03
    sampler's `OpenRouterLlm`.
    """
    try:
        from anthropic import AsyncAnthropic

        return AsyncAnthropic()
    except Exception:  # noqa: BLE001 - missing or malformed credentials
        return None


class SafeAnthropic:
    """The live client. `client=` injects a stand-in for the real SDK."""

    live = True

    def __init__(self, client: Any | None = None) -> None:
        real = client if client is not None else _real_client()
        self.messages = SafeMessages(real, OfflineMessages())


def make_client() -> AnthropicLike:
    """Edge factory: the real client when ``ANTHROPIC_API_KEY`` is set, the
    deterministic one otherwise. This single branch is what lets identical loop
    code run live or fully offline."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return SafeAnthropic()
    return OfflineAnthropic()
