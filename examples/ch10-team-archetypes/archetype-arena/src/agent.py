"""
The one agent primitive every archetype is built from (Ch 10 runnable).

`make_agent(role, system_prompt, llm)` returns an agent whose `ask()` does
exactly one thing: a single LLM call whose text is parsed as JSON and
validated with a pydantic model at the boundary. On a validation failure it
feeds the *typed* error back to the model and retries once (digital common
sense); a second failure raises. `ask()` reports how many underlying calls
it made and their summed usage so the caller's `MetricsCollector` can
account for the retry.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Generic, TypeVar

from llm import Llm, LlmRequest, Usage
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

_FENCE_RE = re.compile(r"^```(?:json)?\s*([\s\S]*?)\s*```$")


def _strip_fences(text: str) -> str:
    """Some models wrap JSON in ```json fences even when asked not to."""
    t = text.strip()
    m = _FENCE_RE.match(t)
    return m.group(1).strip() if m else t


@dataclass
class AskResult(Generic[T]):
    value: T
    usage: Usage
    calls: int  # 1 normally, 2 when the first parse failed and the retry succeeded.


def _try_parse(text: str, schema: type[T]) -> tuple[T | None, str | None]:
    try:
        data = json.loads(_strip_fences(text))
    except json.JSONDecodeError:
        return None, f"Response was not valid JSON. Received: {text[:160]}"
    try:
        value = schema.model_validate(data)
    except ValidationError as exc:
        issues = "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or '(root)'}: {err['msg']}"
            for err in exc.errors()
        )
        return None, f"JSON did not match the required schema: {issues}"
    return value, None


@dataclass
class Agent:
    role: str
    system_prompt: str
    llm: Llm

    async def ask(self, user: str, schema: type[T], model: str | None = None) -> AskResult[T]:
        first = await self.llm.complete(
            LlmRequest(system=self.system_prompt, user=user, model=model, json_mode=True)
        )
        value, error = _try_parse(first.text, schema)
        if value is not None:
            return AskResult(value=value, usage=first.usage, calls=1)

        # Retry once with the typed error fed back to the model.
        retry_user = (
            f"{user}\n\nYour previous reply was rejected. {error}\n"
            "Return ONLY a JSON object that satisfies the schema, no prose, no fences."
        )
        second = await self.llm.complete(
            LlmRequest(system=self.system_prompt, user=retry_user, model=model, json_mode=True)
        )
        value2, error2 = _try_parse(second.text, schema)
        usage = Usage(
            prompt_tokens=first.usage.prompt_tokens + second.usage.prompt_tokens,
            completion_tokens=first.usage.completion_tokens + second.usage.completion_tokens,
        )
        if value2 is not None:
            return AskResult(value=value2, usage=usage, calls=2)
        raise RuntimeError(
            f'Agent "{self.role}" produced unparseable output twice. Last error: {error2}'
        )


def make_agent(role: str, system_prompt: str, llm: Llm) -> Agent:
    return Agent(role=role, system_prompt=system_prompt, llm=llm)
