"""Port of the TypeScript `tests/agent.test.ts` — the full loop.

Happy path, verifier reject, and multi-iteration. The happy-path case re-runs
the result through the pydantic schema, mirroring the TypeScript
`ResultSchema.parse(result)` — the §14.9 contract is that every exit is a valid
`Result`, not merely an object that happens to have the right keys.
"""

from __future__ import annotations

from agent import run_agent
from fakes import FakeChatResponse, make_fake_agent_client, make_fake_verifier_client
from result import Result


def test_happy_path_returns_ok_true_with_the_extracted_final_payload() -> None:
    client = make_fake_agent_client(
        [
            FakeChatResponse(
                content="Thinking... FINAL: forty-two",
                prompt_tokens=5,
                completion_tokens=5,
            )
        ]
    )
    result = run_agent(
        "What is the answer?",
        client=client,
        verifier_client=make_fake_verifier_client("PASS"),
    )

    parsed = Result.model_validate(result.model_dump())
    assert parsed.ok is True
    assert parsed.output == "forty-two"
    assert parsed.iterations == 1
    assert parsed.total_tokens == 10
    assert parsed.reason is None


def test_verifier_reject_returns_ok_false_with_the_reason_prefixed() -> None:
    client = make_fake_agent_client(
        [FakeChatResponse(content="FINAL: garbage", prompt_tokens=1, completion_tokens=1)]
    )
    result = run_agent(
        "real question",
        client=client,
        verifier_client=make_fake_verifier_client("REJECT: wrong"),
    )

    assert result.ok is False
    assert result.reason == "verifier-rejected: wrong"
    assert result.iterations == 1
    assert result.output is None


def test_keeps_looping_while_the_model_has_not_emitted_final_yet() -> None:
    client = make_fake_agent_client(
        [
            FakeChatResponse(
                content="still thinking 1", prompt_tokens=1, completion_tokens=1
            ),
            FakeChatResponse(
                content="still thinking 2", prompt_tokens=1, completion_tokens=1
            ),
            FakeChatResponse(content="FINAL: done", prompt_tokens=1, completion_tokens=1),
        ]
    )
    result = run_agent(
        "multi-step",
        client=client,
        verifier_client=make_fake_verifier_client("PASS"),
    )

    assert result.ok is True
    assert result.output == "done"
    assert result.iterations == 3
    assert len(client.calls) == 3
