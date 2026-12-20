"""The LLM seam (ch03 patterns-sampler) - the ONE interface between every demo
and a model.

Two implementations sit behind :class:`Llm`:
  - :class:`OpenRouterLlm`: real calls via the `openai` SDK against OpenRouter.
  - :class:`MockLlm`: a deterministic, ordered script queue - zero randomness,
    zero wall-clock - so every demo and every offline test is reproducible.

:func:`make_llm` picks between them on `OPENROUTER_API_KEY`. Structured output
is JSON-in-text validated with a small pydantic model at the boundary
(:func:`parse_json`), NOT native tool-calling: one less API surface, and the
mock stays a plain string queue.
"""

from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass
from typing import Protocol, TypeVar
from urllib.parse import urlsplit

from pydantic import BaseModel, TypeAdapter, ValidationError

T = TypeVar("T")

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


def openrouter_base_url() -> str:
    """The API address: OPENROUTER_BASE_URL, else OpenRouter.

    The API key goes with every request, so only https is accepted, or plain
    http to this machine (for a local model).
    """
    url = os.environ.get("OPENROUTER_BASE_URL") or OPENROUTER_BASE_URL
    parts = urlsplit(url)
    if parts.scheme == "https" or (
        parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1", "::1"}
    ):
        return url
    raise ValueError("OPENROUTER_BASE_URL must use https, or http to localhost only")


@dataclass
class LlmRequest:
    system: str
    user: str
    model: str | None = None
    json_mode: bool = False


@dataclass
class LlmResponse:
    text: str
    prompt_tokens: int
    completion_tokens: int


class Llm(Protocol):
    def complete(self, req: LlmRequest) -> LlmResponse: ...

    @property
    def live(self) -> bool:
        """True = talking to a real provider; False = deterministic mock."""
        ...


class _Models:
    """Model tiers, read from env on each access with sensible OpenRouter
    defaults, so tests can monkeypatch the env without import-order games."""

    @property
    def default(self) -> str:
        return os.environ.get("OPENROUTER_MODEL", "~google/gemini-flash-latest")

    @property
    def small(self) -> str:
        return os.environ.get("OPENROUTER_MODEL_SMALL", "~anthropic/claude-haiku-latest")

    @property
    def frontier(self) -> str:
        return os.environ.get("OPENROUTER_MODEL_FRONTIER", "~google/gemini-pro-latest")


models = _Models()


class OpenRouterLlm:
    """Wraps the `openai` SDK, pointed at OpenRouter. Returns real token usage."""

    live = True

    def __init__(self, api_key: str | None = None) -> None:
        from openai import OpenAI

        self._client = OpenAI(
            api_key=api_key or os.environ.get("OPENROUTER_API_KEY", ""),
            base_url=openrouter_base_url(),
        )

    def complete(self, req: LlmRequest) -> LlmResponse:
        kwargs: dict = {}
        if req.json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        response = self._client.chat.completions.create(
            model=req.model or models.default,
            # 4096, not the printed 1024: a reasoning model can spend a small budget on
            # thinking alone and return an empty reply.
            max_tokens=4096,
            messages=[
                {"role": "system", "content": req.system},
                {"role": "user", "content": req.user},
            ],
            **kwargs,
        )
        message = response.choices[0].message
        usage = response.usage
        return LlmResponse(
            text=message.content or "",
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
        )


class MockLlm:
    """Deterministic mock: an ordered queue of canned reply strings. Each
    `complete()` pops the next reply; a drained queue raises loudly (a test
    bug should never be silent). Usage is estimated as `ceil(chars / 4)` - no
    randomness, no clock - so token assertions are stable.
    """

    live = False

    def __init__(self, script: list[str]) -> None:
        self._queue: list[str] = list(script)

    def complete(self, req: LlmRequest) -> LlmResponse:
        if not self._queue:
            raise RuntimeError(
                "MockLlm script drained: no canned reply left for the next "
                "complete(). Extend the demo's SCRIPT to match the run."
            )
        text = self._queue.pop(0)
        return LlmResponse(
            text=text,
            prompt_tokens=math.ceil((len(req.system) + len(req.user)) / 4),
            completion_tokens=math.ceil(len(text) / 4),
        )

    @property
    def remaining(self) -> int:
        """How many scripted replies remain - handy in tests."""
        return len(self._queue)


def make_llm(script: list[str]) -> Llm:
    """Returns :class:`OpenRouterLlm` when `OPENROUTER_API_KEY` is set, else a
    :class:`MockLlm` primed with the demo's own script. This one line is what
    lets identical demo code run live or fully offline."""
    if os.environ.get("OPENROUTER_API_KEY"):
        return OpenRouterLlm()
    return MockLlm(script)


@dataclass
class Parsed:
    ok: bool
    value: object | None = None
    error: str | None = None


_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)\s*```", re.IGNORECASE)


def _strip_fences(text: str) -> str:
    """Strip an optional ```json ... ``` markdown fence some models add."""
    match = _FENCE_RE.search(text)
    return (match.group(1) if match else text).strip()


def parse_json(model: type[BaseModel] | TypeAdapter[T], text: str) -> Parsed:
    """The structured-output boundary: JSON-in-text -> pydantic validation.

    On failure returns a typed error STRING the caller feeds back to the model
    on the next turn (digital common sense) - it never raises on bad model
    output.
    """
    try:
        raw = json.loads(_strip_fences(text))
    except json.JSONDecodeError as exc:
        return Parsed(ok=False, error=f"invalid JSON: {exc}")

    try:
        if isinstance(model, TypeAdapter):
            value = model.validate_python(raw)
        else:
            value = model.model_validate(raw)
    except ValidationError as exc:
        msg = "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or '(root)'}: {err['msg']}"
            for err in exc.errors()
        )
        return Parsed(ok=False, error=f"schema mismatch: {msg}")

    return Parsed(ok=True, value=value)
