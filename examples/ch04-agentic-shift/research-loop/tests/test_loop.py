"""Unit tests for src/loop.py — port of tests/loop.test.ts.

No API key required — the Anthropic client is a scripted fake passed straight
into `run_loop`, and the checkpoint store points at pytest's `tmp_path`.
Nothing is monkeypatched. Tests cover:
  - Golden path: agent answers immediately (no tool call)
  - Golden path: agent calls web_search once then answers
  - Checkpoint resume: loop picks up mid-session from saved state
  - Iteration ceiling: loop hard-stops at max_iter and returns best-effort
  - ACI boundary: loop rejects a tool call with an invalid query
  - Multiple tool calls in a single session
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from checkpoint import Checkpoint, CheckpointStore
from llm import AnthropicLike, ScriptedAnthropic
from llm import text_message as text_response
from llm import tool_use_message as tool_response
from loop import MAX_ITER, LoopConfig, run_loop
from pydantic import ValidationError

Runner = Callable[[str, str, AnthropicLike], str]


def mock_client(responses: list[dict[str, Any]]) -> ScriptedAnthropic:
    """Client whose `messages.create` returns items from `responses` in order."""
    return ScriptedAnthropic(responses)


# ── test fixtures ─────────────────────────────────────────────────────────────


@pytest.fixture
def store(tmp_path: Path) -> CheckpointStore:
    return CheckpointStore(tmp_path)


@pytest.fixture
def agent(store: CheckpointStore) -> Runner:
    """Runs the loop with the injected client, against the temp-dir store."""

    def run(thread_id: str, goal: str, client: AnthropicLike) -> str:
        return asyncio.run(
            run_loop(
                thread_id,
                goal,
                client=client,
                store=store,
                config=LoopConfig(model="claude-sonnet-4-6"),
            )
        )

    return run


# ── golden path: immediate answer (no tool call) ──────────────────────────────


def test_returns_the_answer_text_when_the_llm_answers_on_the_first_turn(agent: Runner) -> None:
    client = mock_client([text_response("The answer is 42.")])
    result = agent("t-immediate", "What is 6 x 7?", client)
    assert result == "The answer is 42."


def test_creates_a_checkpoint_file_after_answering(agent: Runner, store: CheckpointStore) -> None:
    agent("t-ck-created", "Hello", mock_client([text_response("Done.")]))
    assert len(store.load("t-ck-created").messages) > 0


def test_leaves_iter_at_zero_when_no_tool_calls_were_made(
    agent: Runner, store: CheckpointStore
) -> None:
    agent("t-iter-zero", "Simple question", mock_client([text_response("No search needed.")]))
    assert store.load("t-iter-zero").iter == 0


def test_the_model_call_carries_the_configured_model_and_the_tool(agent: Runner) -> None:
    client = mock_client([text_response("Hi")])
    agent("t-call-shape", "Question", client)
    call = client.messages.calls[0]
    assert call.model == "claude-sonnet-4-6"
    assert call.max_tokens == 1024
    assert call.tools is not None
    assert call.tools[0]["name"] == "web_search"


# ── golden path: one tool call then answer ────────────────────────────────────


def test_returns_the_final_answer_after_one_search_and_response(agent: Runner) -> None:
    client = mock_client(
        [
            tool_response("tu_1", "EU AI Act GPAI timeline"),
            text_response("The enforcement starts in August 2025."),
        ]
    )
    assert "August 2025" in agent("t-one-tool", "EU AI Act?", client)


def test_increments_iter_to_one_after_one_tool_call(
    agent: Runner, store: CheckpointStore
) -> None:
    client = mock_client(
        [tool_response("tu_2", "some query"), text_response("Answer after search.")]
    )
    agent("t-iter-one", "Question", client)
    assert store.load("t-iter-one").iter == 1


def test_appends_tool_result_to_messages_in_anthropic_format(
    agent: Runner, store: CheckpointStore
) -> None:
    client = mock_client([tool_response("tu_3", "test query here"), text_response("Done.")])
    agent("t-msg-format", "Anything", client)
    messages = store.load("t-msg-format").messages
    tool_result_messages = [
        m
        for m in messages
        if m["role"] == "user"
        and isinstance(m["content"], list)
        and any(b["type"] == "tool_result" for b in m["content"])
    ]
    assert tool_result_messages


# ── golden path: multiple tool calls ──────────────────────────────────────────


def test_handles_two_sequential_searches_before_answering(
    agent: Runner, store: CheckpointStore
) -> None:
    client = mock_client(
        [
            tool_response("tu_a", "first search query"),
            tool_response("tu_b", "second search query"),
            text_response("Synthesized answer."),
        ]
    )
    assert agent("t-two-tools", "Complex question", client) == "Synthesized answer."
    assert store.load("t-two-tools").iter == 2


def test_handles_two_tool_use_blocks_in_a_single_assistant_turn(
    agent: Runner, store: CheckpointStore
) -> None:
    # The real model can return multiple tool_use blocks in one turn.
    # Each must receive a corresponding tool_result in the same user message.
    parallel_tool_response = {
        "id": "msg_parallel",
        "type": "message",
        "role": "assistant",
        "content": [
            {
                "type": "tool_use",
                "id": "tu_p1",
                "name": "web_search",
                "input": {"query": "parallel query one"},
            },
            {
                "type": "tool_use",
                "id": "tu_p2",
                "name": "web_search",
                "input": {"query": "parallel query two"},
            },
        ],
        "model": "claude-sonnet-4-6",
        "stop_reason": "tool_use",
        "stop_sequence": None,
        "usage": {"input_tokens": 20, "output_tokens": 10},
    }

    client = mock_client(
        [parallel_tool_response, text_response("Combined answer from both searches.")]
    )
    result = agent("t-parallel-tools", "Multi-part question", client)
    assert result == "Combined answer from both searches."

    checkpoint = store.load("t-parallel-tools")
    # One iteration consumed both tool calls
    assert checkpoint.iter == 1

    # The user turn following the parallel tool call carries two tool_result blocks
    paired = [
        m
        for m in checkpoint.messages
        if m["role"] == "user"
        and isinstance(m["content"], list)
        and len([b for b in m["content"] if b["type"] == "tool_result"]) == 2
    ]
    assert paired


# ── checkpoint resume ─────────────────────────────────────────────────────────


def test_resumes_from_a_pre_existing_checkpoint_without_replaying_earlier_messages(
    agent: Runner, store: CheckpointStore
) -> None:
    # Pre-seed a checkpoint that is 1 iter in
    store.save(
        Checkpoint(
            thread_id="t-resume",
            messages=[
                {"role": "user", "content": "Original question"},
                {
                    "role": "assistant",
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "tu_old",
                            "name": "web_search",
                            "input": {"query": "prior search"},
                        }
                    ],
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": "tu_old",
                            "content": "prior result",
                        }
                    ],
                },
            ],
            iter=1,
        )
    )

    client = mock_client([text_response("Resumed answer.")])
    assert agent("t-resume", "Original question", client) == "Resumed answer."

    # The fake should have been called exactly once (resumed, not replayed)
    assert len(client.messages.calls) == 1
    # Key invariant: the first message is the original user goal (not a second copy).
    sent = client.messages.calls[0].messages
    assert sent[0] == {"role": "user", "content": "Original question"}
    user_goal_messages = [
        m for m in sent if m["role"] == "user" and m["content"] == "Original question"
    ]
    assert len(user_goal_messages) == 1


def test_returns_cached_answer_when_checkpoint_ends_with_a_completed_assistant_turn(
    agent: Runner, store: CheckpointStore
) -> None:
    store.save(
        Checkpoint(
            thread_id="t-cached",
            messages=[
                {"role": "user", "content": "Original question"},
                {
                    "role": "assistant",
                    "content": [{"type": "text", "text": "Cached answer text."}],
                },
            ],
            iter=0,
        )
    )

    # the fake should never be called
    client = mock_client([])
    assert agent("t-cached", "Original question", client) == "Cached answer text."
    assert client.messages.calls == []


def test_does_not_return_cached_answer_when_checkpoint_ends_with_a_pending_tool_use(
    agent: Runner, store: CheckpointStore
) -> None:
    # Checkpoint ends with a tool_result — the loop must continue
    store.save(
        Checkpoint(
            thread_id="t-pending-tool",
            messages=[
                {"role": "user", "content": "Question"},
                {
                    "role": "assistant",
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "tu_pending",
                            "name": "web_search",
                            "input": {"query": "query here"},
                        }
                    ],
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": "tu_pending",
                            "content": "some result",
                        }
                    ],
                },
            ],
            iter=1,
        )
    )

    client = mock_client([text_response("Continued answer.")])
    assert agent("t-pending-tool", "Question", client) == "Continued answer."
    assert len(client.messages.calls) == 1


def test_does_not_push_the_user_goal_again_when_resuming(
    agent: Runner, store: CheckpointStore
) -> None:
    store.save(
        Checkpoint(
            thread_id="t-no-double-push",
            messages=[{"role": "user", "content": "Already there"}],
            iter=0,
        )
    )

    agent("t-no-double-push", "Already there", mock_client([text_response("OK")]))

    messages = store.load("t-no-double-push").messages
    # Should still be 1 user message (not doubled)
    assert len([m for m in messages if m["role"] == "user"]) == 1


# ── iteration ceiling ─────────────────────────────────────────────────────────


def _ceiling_script(prefix: str, final: str) -> list[dict[str, Any]]:
    """max_iter tool responses, then one best-effort answer."""
    script: list[dict[str, Any]] = [
        tool_response(f"{prefix}_{i}", f"search query {i}") for i in range(MAX_ITER)
    ]
    script.append(text_response(final))
    return script


def test_stops_after_max_iter_iterations_and_returns_a_best_effort_answer(agent: Runner) -> None:
    client = mock_client(_ceiling_script("tu_ceil", "Best effort answer given limited iterations."))
    result = agent("t-ceiling", "Hard question", client)
    assert result == "Best effort answer given limited iterations."


def test_persists_iter_equal_to_max_iter_in_the_checkpoint_after_ceiling(
    agent: Runner, store: CheckpointStore
) -> None:
    agent("t-ceiling-iter", "Question", mock_client(_ceiling_script("tu_c2", "Best effort.")))
    assert store.load("t-ceiling-iter").iter == MAX_ITER


def test_the_ceiling_request_drops_the_tools_and_adds_the_best_effort_prompt(
    agent: Runner,
) -> None:
    client = mock_client(_ceiling_script("tu_c3", "Best effort."))
    agent("t-ceiling-shape", "Question", client)

    final_call = client.messages.calls[-1]
    assert final_call.tools is None
    assert "iteration limit" in final_call.messages[-1]["content"]


# ── ACI boundary: invalid tool arguments ──────────────────────────────────────


def test_raises_when_the_llm_emits_a_query_shorter_than_three_chars(agent: Runner) -> None:
    with pytest.raises(ValidationError):
        agent("t-schema-error", "Some question", mock_client([tool_response("tu_bad", "ab")]))


def test_raises_when_the_llm_emits_a_tool_call_with_no_query_field(agent: Runner) -> None:
    bad = tool_response("tu_no_query", "placeholder")
    bad["content"] = [
        {"type": "tool_use", "id": "tu_no_query", "name": "web_search", "input": {}}
    ]
    with pytest.raises(ValidationError):
        agent("t-schema-missing", "Question", mock_client([bad]))


# ── message accumulation ──────────────────────────────────────────────────────


def test_starts_messages_with_the_user_goal_on_a_fresh_thread(
    agent: Runner, store: CheckpointStore
) -> None:
    agent("t-start-msg", "The question", mock_client([text_response("Hi")]))
    assert store.load("t-start-msg").messages[0] == {"role": "user", "content": "The question"}


def test_final_message_is_from_the_assistant(agent: Runner, store: CheckpointStore) -> None:
    agent("t-last-msg", "Anything", mock_client([text_response("Final answer")]))
    assert store.load("t-last-msg").messages[-1]["role"] == "assistant"
