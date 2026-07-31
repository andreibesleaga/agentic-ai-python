"""The ReAct loop (ch04 research-loop) — the agentic shift, at its smallest.

A classical pipeline decides its steps at design time. This loop decides them
at run time: the model chooses whether to call a tool, reads the observation,
and chooses again — bounded only by ``max_iter`` and a checkpoint written after
every super-step.

    Thought  -> the model emits a tool_use block
    Act      -> the ACI boundary validates it, then web_search() runs
    Observe  -> the result goes back as a tool_result
    ...      -> repeat, until the model answers with text instead

A port of ``src/loop.ts``: same control flow, same tool schema, same message
shapes, same iteration ceiling and best-effort fallback. The collaborators that
touch the outside world — the model client, the checkpoint store, the trace
printer — are passed in, so the loop itself reads no environment variable,
opens no file and knows no clock.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from checkpoint import Checkpoint, CheckpointStore
from llm import AnthropicLike, Block, content_blocks, model_id
from tools import WEB_SEARCH_TOOL, WebSearchInput, web_search

MAX_ITER = 6
MAX_TOKENS = 1024

CEILING_PROMPT = (
    "You have reached the iteration limit. Please give the best answer you can "
    "with the information gathered so far."
)


@dataclass(frozen=True)
class LoopConfig:
    """Everything the loop needs that is not state. Resolved at the edge."""

    model: str
    max_iter: int = MAX_ITER
    max_tokens: int = MAX_TOKENS

    @classmethod
    def from_env(cls) -> LoopConfig:
        return cls(model=model_id())


TraceLog = Callable[[str, str], None]
Now = Callable[[], datetime]


def _utc_now() -> datetime:
    return datetime.now(UTC)


def print_trace(tag: str, body: str, now: Now = _utc_now) -> None:
    """The trace adapter — the only thing here that prints or reads a clock.
    The clock is a parameter, so no behaviour depends on the wall clock."""
    print(f"[{now().isoformat()[11:19]}] {tag.ljust(12)} {body}")


def _clip(text: str, limit: int) -> str:
    return text[:limit] + ("..." if len(text) > limit else "")


def _answer_text(blocks: list[Block]) -> str:
    return "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text")


def cached_answer(state: Checkpoint) -> str | None:
    """The saved session's final answer, if it already ended with one.

    A checkpoint whose last turn is an assistant message with no pending
    tool_use is a finished session: replaying it must not call the model.
    """
    if not state.messages:
        return None
    last = state.messages[-1]
    if last.get("role") != "assistant":
        return None
    blocks = last.get("content")
    if not isinstance(blocks, list):
        return None
    if any(b.get("type") == "tool_use" for b in blocks):
        return None
    return _answer_text(blocks)


def _open_session(state: Checkpoint, user_goal: str, log: TraceLog) -> str | None:
    """Seed a fresh thread, or resume one. Returns a cached answer if done."""
    if not state.messages:
        state.messages.append({"role": "user", "content": user_goal})
        log("USER", user_goal)
        return None

    log("RESUME", f"thread={state.thread_id} iter={state.iter}")
    answer = cached_answer(state)
    if answer is not None:
        log("CACHED", "returning completed answer from checkpoint")
    return answer


async def _act(tool_use: Block, log: TraceLog) -> Block:
    """Act + Observe for one tool_use block, through the ACI boundary."""
    log("THOUGHT", f"tool: {tool_use.get('name')}  args: {json.dumps(tool_use.get('input'))}")
    args = WebSearchInput.model_validate(tool_use.get("input"))
    observation = await web_search(args)
    log("OBSERVE", _clip(observation, 100))
    return {"type": "tool_result", "tool_use_id": tool_use["id"], "content": observation}


async def _react(
    state: Checkpoint,
    client: AnthropicLike,
    store: CheckpointStore,
    config: LoopConfig,
    log: TraceLog,
) -> str | None:
    """The loop proper. Returns the answer, or None if the ceiling is reached."""
    while state.iter < config.max_iter:
        response = await client.messages.create(
            model=config.model,
            max_tokens=config.max_tokens,
            messages=state.messages,
            tools=[WEB_SEARCH_TOOL],
        )
        blocks = content_blocks(response)
        state.messages.append({"role": "assistant", "content": blocks})

        tool_uses = [b for b in blocks if b.get("type") == "tool_use"]
        if not tool_uses:
            answer = _answer_text(blocks)
            log("ANSWER", _clip(answer, 120))
            store.save(state)
            return answer

        # Parallel tool calls in one turn each get their own tool_result, and
        # all of them travel back in a single user message.
        results = await asyncio.gather(*(_act(t, log) for t in tool_uses))
        state.messages.append({"role": "user", "content": list(results)})

        state.iter += 1
        store.save(state)

    return None


async def _best_effort(
    state: Checkpoint,
    client: AnthropicLike,
    store: CheckpointStore,
    config: LoopConfig,
    log: TraceLog,
) -> str:
    """One final, tool-less turn once the iteration ceiling is hit."""
    log("CEILING", f"max iterations ({config.max_iter}) reached; requesting best-effort answer")
    response = await client.messages.create(
        model=config.model,
        max_tokens=config.max_tokens,
        messages=[*state.messages, {"role": "user", "content": CEILING_PROMPT}],
    )
    blocks = content_blocks(response)
    state.messages.append({"role": "assistant", "content": blocks})
    store.save(state)

    answer = _answer_text(blocks)
    log("ANSWER", _clip(answer, 120))
    return answer


async def run_loop(
    thread_id: str,
    user_goal: str,
    *,
    client: AnthropicLike,
    store: CheckpointStore,
    config: LoopConfig,
    log: TraceLog = print_trace,
) -> str:
    """Runs the autonomous ReAct research loop and returns the final answer."""
    state = store.load(thread_id)

    cached = _open_session(state, user_goal, log)
    if cached is not None:
        return cached

    answer = await _react(state, client, store, config, log)
    if answer is not None:
        return answer

    return await _best_effort(state, client, store, config, log)
