"""Shared contracts for the orchestrator and the channel adapters (ch13).

Kept dependency-free on purpose — the whole test suite imports these types
without spinning up an LLM client or an MCP subprocess. Port of the TypeScript
`src/types.ts`; its discriminated `AgentResult` union becomes two frozen
dataclasses that carry the same field names and are told apart by `.ok`.

Named `agent_types` rather than `types`: this example's `src/` goes on
`sys.path`, and a module called `types.py` there would shadow the standard
library's `types` for anything imported later in the process.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

# The two channels this agent speaks. Adding a third means one more adapter
# module and one more literal — nothing else in the orchestrator changes.
Channel = Literal["telegram", "cli"]

# Exactly the media types the Anthropic Messages API accepts as base64 images.
ImageMime = Literal["image/png", "image/jpeg", "image/gif", "image/webp"]

# How an adapter sends a reply back on its own channel.
Reply = Callable[[str], Awaitable[None]]

#: A clock returns milliseconds. Monotonic, never wall-clock. Everything that
#: measures time takes one of these as a parameter, so tests inject a fake and
#: no assertion in this example depends on how fast the machine is.
Clock = Callable[[], float]


def monotonic_ms() -> float:
    """The production clock: monotonic milliseconds from an arbitrary epoch."""
    return time.monotonic() * 1000.0


@dataclass
class ChannelMessage:
    """One inbound message, normalised so the orchestrator never knows which
    channel it came from."""

    from_id: str
    channel: Channel
    session_id: str
    text: str
    reply: Reply
    image_base64: str | None = None
    image_mime: ImageMime | None = None


@dataclass
class Span:
    """One OTel-shaped span: a name, flat attributes, and a duration."""

    name: str
    attrs: dict[str, Any]
    ms: float


@dataclass(frozen=True)
class Usage:
    """Token usage for one model call — the unit the budget charges against."""

    input_tokens: int = 0
    output_tokens: int = 0


FailureReason = Literal["pairing_required", "budget_exceeded", "tool_error", "llm_error"]


@dataclass(frozen=True)
class AgentOk:
    """A completed run: `output` is the text to send back on the channel."""

    output: str
    trace: list[Span]
    ok: Literal[True] = True


@dataclass(frozen=True)
class AgentFailure:
    """A refused or halted run. `reason` is a closed set so a channel adapter
    can react to it programmatically; `detail` is for humans."""

    reason: FailureReason
    trace: list[Span]
    detail: str | None = None
    ok: Literal[False] = False


AgentResult = AgentOk | AgentFailure
