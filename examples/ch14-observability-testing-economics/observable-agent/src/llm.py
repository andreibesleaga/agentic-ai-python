"""The LLM seam (ch14 observable-agent) — the ONE place a model call is made.

The TypeScript original constructs its clients inline (`new OpenAI(...)` in
`agent.ts`, `new Anthropic(...)` in `verifier.ts`) and throws when the key is
missing. This port pulls both constructions into one module so it can honour
this repo's **offline-fallback invariant**:

  - key present  → real provider call;
  - key absent   → deterministic scripted output;
  - key present but the call raises → the *same* deterministic output, never a
    crash, never a leaked provider error.

Two SDKs on purpose, exactly as the TypeScript version: `openai` drives the
ReAct loop against OpenRouter's OpenAI-shaped surface, and `anthropic` drives
the verifier against OpenRouter's Anthropic-shaped surface. §14.6.2's Byzantine
argument is that the check should not share a failure mode with the thing it is
checking — so it differs at both layers, SDK *and* model family.

The response objects below are deliberately the narrow slice the agent reads
(`choices[0].message.content`, `usage.prompt_tokens`, ...). Both the real SDK
objects and the offline stubs expose it, and so do the test fakes.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from config import (
    OPENROUTER_ANTHROPIC_BASE_URL,
    OPENROUTER_BASE_URL,
    get_api_key,
    has_api_key,
)

ChatMessage = dict[str, str]


# --------------------------------------------------------------------------
# The narrow response shapes (the slice of each SDK the example actually reads)
# --------------------------------------------------------------------------


@dataclass
class ChatUsage:
    prompt_tokens: int
    completion_tokens: int


@dataclass
class ChatMessageOut:
    role: str
    content: str | None


@dataclass
class ChatChoice:
    message: ChatMessageOut


@dataclass
class ChatResponse:
    choices: list[ChatChoice]
    usage: ChatUsage | None = None


@dataclass
class TextBlock:
    """One Anthropic-shaped content block. Only `type == "text"` is read."""

    text: str
    type: str = "text"


@dataclass
class VerifierResponse:
    content: list[TextBlock] = field(default_factory=list)


# --------------------------------------------------------------------------
# Client protocols — narrow on purpose so tests can inject fakes (TS `AgentClient`)
# --------------------------------------------------------------------------


class Completions(Protocol):
    def create(
        self, *, model: str, max_tokens: int, messages: list[ChatMessage]
    ) -> ChatResponse: ...


class Chat(Protocol):
    completions: Completions


class AgentClient(Protocol):
    """Minimal slice of the OpenAI client the loop uses: `chat.completions.create`."""

    chat: Chat


class Messages(Protocol):
    def create(
        self, *, model: str, max_tokens: int, messages: list[ChatMessage]
    ) -> VerifierResponse: ...


class VerifierClient(Protocol):
    """Minimal slice of the Anthropic client the verifier uses: `messages.create`."""

    messages: Messages


class _Namespace:
    """Tiny adapter that gives a bound function the SDKs' `a.b.create(...)` shape."""

    def __init__(self, create: Callable[..., Any]) -> None:
        self.create = create


class _Chat:
    def __init__(self, completions: Any) -> None:
        self.completions = completions


# --------------------------------------------------------------------------
# Offline clients — deterministic, no clock, no network
# --------------------------------------------------------------------------

OFFLINE_NOTE = "[offline] no OPENROUTER_API_KEY set - deterministic stub reply."


def _estimate_tokens(text: str) -> int:
    """`ceil(chars / 4)` — the same crude, deterministic estimate ch03 uses."""
    return math.ceil(len(text) / 4)


class OfflineAgentClient:
    """Answers in one turn, always emitting the `FINAL:` stop token.

    Keeping the stub to a single iteration is the honest choice: it exercises
    the loop's happy path (plan → FINAL → verify → typed Result) end to end
    without pretending a canned string is reasoning. The guardrail and
    circuit-breaker paths are exercised by the test fakes, which can script
    token spend precisely.
    """

    live = False

    def __init__(self) -> None:
        self.chat = _Chat(_Namespace(self._create))

    def _create(
        self, *, model: str, max_tokens: int, messages: list[ChatMessage]
    ) -> ChatResponse:
        goal = messages[0]["content"] if messages else ""
        text = f"{OFFLINE_NOTE} FINAL: offline stub answer for goal: {goal}"
        prompt_chars = sum(len(m["content"]) for m in messages)
        return ChatResponse(
            choices=[ChatChoice(message=ChatMessageOut(role="assistant", content=text))],
            usage=ChatUsage(
                prompt_tokens=_estimate_tokens("x" * prompt_chars),
                completion_tokens=_estimate_tokens(text),
            ),
        )


class OfflineVerifierClient:
    """Always PASSes. A stub verifier that rejected would make the keyless run
    exit non-zero for a reason that has nothing to do with the code under
    study; the REJECT parsing paths are covered by `tests/test_verifier.py`."""

    live = False

    def __init__(self) -> None:
        self.messages = _Namespace(self._create)

    def _create(
        self, *, model: str, max_tokens: int, messages: list[ChatMessage]
    ) -> VerifierResponse:
        return VerifierResponse(content=[TextBlock(text="PASS")])


# --------------------------------------------------------------------------
# Live clients — real SDKs, each wrapped so a provider error degrades instead
# of crashing (third arm of the offline-fallback invariant)
# --------------------------------------------------------------------------


class OpenRouterAgentClient:
    """`openai` SDK pointed at OpenRouter, normalised to :class:`ChatResponse`."""

    live = True

    def __init__(self) -> None:
        from openai import OpenAI

        self._client = OpenAI(api_key=get_api_key(), base_url=OPENROUTER_BASE_URL)
        self._fallback = OfflineAgentClient()
        self.chat = _Chat(_Namespace(self._create))

    def _create(
        self, *, model: str, max_tokens: int, messages: list[ChatMessage]
    ) -> ChatResponse:
        try:
            raw = self._client.chat.completions.create(
                model=model,
                max_tokens=max_tokens,
                messages=messages,  # type: ignore[arg-type]
            )
        except Exception:
            # Never leak the provider error into the agent loop: the guardrails
            # own the failure taxonomy, not the transport.
            return self._fallback.chat.completions.create(
                model=model, max_tokens=max_tokens, messages=messages
            )
        usage = raw.usage
        return ChatResponse(
            choices=[
                ChatChoice(
                    message=ChatMessageOut(
                        role="assistant", content=raw.choices[0].message.content
                    )
                )
            ],
            usage=(
                ChatUsage(
                    prompt_tokens=usage.prompt_tokens,
                    completion_tokens=usage.completion_tokens,
                )
                if usage
                else None
            ),
        )


class OpenRouterVerifierClient:
    """`anthropic` SDK pointed at OpenRouter's Anthropic-shaped surface.

    OpenRouter accepts the Anthropic Messages API shape and dispatches to the
    model named in `model`, including non-Claude models — so `~openai/gpt-mini-latest`
    is reachable through the Anthropic SDK. If a future OpenRouter change
    rejects that combination, swap this class for an `openai`-SDK one (one
    constructor + one method name); the verdict parsing does not move.
    """

    live = True

    def __init__(self) -> None:
        from anthropic import Anthropic

        self._client = Anthropic(
            api_key=get_api_key(), base_url=OPENROUTER_ANTHROPIC_BASE_URL
        )
        self._fallback = OfflineVerifierClient()
        self.messages = _Namespace(self._create)

    def _create(
        self, *, model: str, max_tokens: int, messages: list[ChatMessage]
    ) -> VerifierResponse:
        try:
            raw = self._client.messages.create(
                model=model,
                max_tokens=max_tokens,
                messages=messages,  # type: ignore[arg-type]
            )
        except Exception:
            return self._fallback.messages.create(
                model=model, max_tokens=max_tokens, messages=messages
            )
        return VerifierResponse(
            content=[
                TextBlock(text=getattr(block, "text", ""), type=getattr(block, "type", ""))
                for block in raw.content
            ]
        )


# --------------------------------------------------------------------------
# The selection point — the one line that makes offline and live the same code
# --------------------------------------------------------------------------


def make_agent_client() -> AgentClient:
    """TypeScript `createAgentClient()`, plus the keyless branch."""
    if has_api_key():
        return OpenRouterAgentClient()
    return OfflineAgentClient()


def make_verifier_client() -> VerifierClient:
    """TypeScript `createVerifierClient()`, plus the keyless branch."""
    if has_api_key():
        return OpenRouterVerifierClient()
    return OfflineVerifierClient()
