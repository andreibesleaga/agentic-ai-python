"""Test doubles for the agent's OpenAI / Anthropic clients.

Port of the TypeScript `tests/fakes.ts`. The agent and the verifier both accept
a narrow client interface as a keyword argument, so these can be hand-injected
without any module patching — the fake *is* the seam, there is no monkeypatch
anywhere in this suite.

One deviation from the TypeScript fakes: `FakeChatResponse.delayMs` is dropped.
It existed there to simulate latency, but no test used it — the wall-clock
guard is tested with an injected synthetic clock instead, and this repo forbids
`sleep()` in tests outright.
"""

from __future__ import annotations

from dataclasses import dataclass

from llm import (
    ChatChoice,
    ChatMessage,
    ChatMessageOut,
    ChatResponse,
    ChatUsage,
    TextBlock,
    VerifierResponse,
)


@dataclass
class FakeChatCall:
    """One recorded `chat.completions.create` call."""

    iteration: int
    model: str
    message_count: int


@dataclass
class FakeChatResponse:
    """One scripted reply, with the token usage the agent should book for it."""

    content: str
    prompt_tokens: int
    completion_tokens: int


class FakeAgentClient:
    """An `AgentClient` returning the caller-supplied responses, in order.

    Captures every call's model + iteration for later assertions. When the
    script runs out it repeats the last entry, matching the TypeScript fake.
    """

    def __init__(self, responses: list[FakeChatResponse]) -> None:
        self.calls: list[FakeChatCall] = []
        self._responses = responses
        self._index = 0
        self.chat = _FakeChat(self)

    def _create(
        self, *, model: str, max_tokens: int, messages: list[ChatMessage]
    ) -> ChatResponse:
        self.calls.append(
            FakeChatCall(
                iteration=self._index, model=model, message_count=len(messages)
            )
        )
        if self._index < len(self._responses):
            reply = self._responses[self._index]
        elif self._responses:
            reply = self._responses[-1]
        else:
            reply = FakeChatResponse(content="noop", prompt_tokens=0, completion_tokens=0)
        self._index += 1
        return ChatResponse(
            choices=[
                ChatChoice(message=ChatMessageOut(role="assistant", content=reply.content))
            ],
            usage=ChatUsage(
                prompt_tokens=reply.prompt_tokens,
                completion_tokens=reply.completion_tokens,
            ),
        )


class _FakeChat:
    def __init__(self, owner: FakeAgentClient) -> None:
        self.completions = _FakeCompletions(owner)


class _FakeCompletions:
    def __init__(self, owner: FakeAgentClient) -> None:
        self.create = owner._create


class FakeVerifierClient:
    """A `VerifierClient` whose `messages.create` returns a single text block."""

    def __init__(self, reply: str) -> None:
        self._reply = reply
        self.messages = _FakeMessages(self)

    def _create(
        self, *, model: str, max_tokens: int, messages: list[ChatMessage]
    ) -> VerifierResponse:
        return VerifierResponse(content=[TextBlock(text=self._reply)])


class _FakeMessages:
    def __init__(self, owner: FakeVerifierClient) -> None:
        self.create = owner._create


def make_fake_agent_client(responses: list[FakeChatResponse]) -> FakeAgentClient:
    """TypeScript `makeFakeAgentClient` — the returned object carries `.calls`."""
    return FakeAgentClient(responses)


def make_fake_verifier_client(reply: str) -> FakeVerifierClient:
    """TypeScript `makeFakeVerifierClient`."""
    return FakeVerifierClient(reply)
