"""Port of the TypeScript `tests/orchestrator.test.ts`, case for case.

Every collaborator is a fake injected through `HybridContext`, so these tests
need no network, no key and no monkeypatching.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fakes import FakeLlm, FakeMcpClient, FakeSandbox
from llm import PlanProposal
from orchestrator import HybridContext, run_hybrid_agent
from sandbox import SandboxExecResult


@pytest.fixture
def reflections_path(tmp_path: Path) -> Path:
    return tmp_path / "reflections.jsonl"


class TestHappyPaths:
    def test_dispatches_a_tool_step_through_mcp(self, reflections_path: Path) -> None:
        llm = FakeLlm(
            [
                PlanProposal(
                    tokens_used=100,
                    candidate={
                        "steps": [{"kind": "tool", "tool": "query_orders", "args": {"limit": 5}}]
                    },
                )
            ]
        )
        mcp = FakeMcpClient({"rows": [{"id": "ord-1"}]})
        sandbox = FakeSandbox()

        result = run_hybrid_agent(
            "get orders",
            HybridContext(
                llm=llm,
                sandbox=sandbox,
                mcp=mcp,
                budget_tokens=1000,
                max_iter=5,
                reflections_path=str(reflections_path),
            ),
        )

        assert result.ok is True
        assert result.iterations == 1
        assert result.total_tokens == 100
        assert len(mcp.calls) == 1
        assert mcp.calls[0].name == "query_orders"
        assert mcp.calls[0].args["limit"] == 5
        assert sandbox.calls == []

    def test_dispatches_an_exec_step_through_the_sandbox(self, reflections_path: Path) -> None:
        llm = FakeLlm(
            [
                PlanProposal(
                    tokens_used=50,
                    candidate={"steps": [{"kind": "exec", "command": "echo hello"}]},
                )
            ]
        )
        mcp = FakeMcpClient()
        sandbox = FakeSandbox(
            SandboxExecResult(stdout="hello\n", stderr="", exit_code=0, tokens_used=0)
        )

        result = run_hybrid_agent(
            "run echo",
            HybridContext(
                llm=llm, sandbox=sandbox, mcp=mcp, reflections_path=str(reflections_path)
            ),
        )

        assert result.ok is True
        assert sandbox.calls == ["echo hello"]
        assert mcp.calls == []


class TestExhaustionWritesAReflection:
    """§6.4 Experience Buffer — every exhaustion path leaves a record."""

    def test_budget_exhausted(self, reflections_path: Path) -> None:
        # Iteration 1: the LLM spends 2000 tokens but returns a malformed plan
        # → schema reject, loop continues. Iteration 2: the top-of-loop guard
        # sees spent=2000 >= budget=1500 and stops before another LLM call.
        llm = FakeLlm(
            [
                PlanProposal(tokens_used=2000, candidate={"_parseError": "junk"}),
                PlanProposal(
                    tokens_used=2000,
                    candidate={"steps": [{"kind": "exec", "command": "echo b"}]},
                ),
            ]
        )

        result = run_hybrid_agent(
            "burn budget",
            HybridContext(
                llm=llm,
                sandbox=FakeSandbox(),
                mcp=FakeMcpClient(),
                budget_tokens=1500,
                max_iter=5,
                reflections_path=str(reflections_path),
            ),
        )

        assert result.ok is False
        assert result.reason == "budget-exhausted"
        assert result.iterations == 2

        lines = reflections_path.read_text(encoding="utf-8").strip().split("\n")
        assert len(lines) == 1
        assert json.loads(lines[0])["reason"] == "budget-exhausted"

    def test_iteration_cap(self, reflections_path: Path) -> None:
        llm = FakeLlm([PlanProposal(tokens_used=10, candidate={"_parseError": "junk"})])

        result = run_hybrid_agent(
            "never-valid",
            HybridContext(
                llm=llm,
                sandbox=FakeSandbox(),
                mcp=FakeMcpClient(),
                budget_tokens=100_000,
                max_iter=3,
                reflections_path=str(reflections_path),
            ),
        )

        assert result.ok is False
        assert result.reason == "iteration-cap"
        assert result.iterations == 3

        record = json.loads(reflections_path.read_text(encoding="utf-8").strip())
        assert record["reason"] == "iteration-cap"
        assert isinstance(record["trace"], list)

    def test_schema_reject_is_captured_and_the_loop_continues(
        self, reflections_path: Path
    ) -> None:
        llm = FakeLlm(
            [
                PlanProposal(tokens_used=5, candidate={"steps": "not-a-list"}),
                PlanProposal(
                    tokens_used=5,
                    candidate={"steps": [{"kind": "exec", "command": "echo ok"}]},
                ),
            ]
        )

        result = run_hybrid_agent(
            "recover",
            HybridContext(
                llm=llm,
                sandbox=FakeSandbox(),
                mcp=FakeMcpClient(),
                budget_tokens=100_000,
                max_iter=5,
                reflections_path=str(reflections_path),
            ),
        )

        assert result.ok is True
        assert result.trace[0] == {"rejected": "schema"}
        assert result.iterations == 2
        assert not reflections_path.exists()


def test_malformed_step_shape_executes_nothing(reflections_path: Path) -> None:
    """A `tool` step with no tool name never reaches the MCP client."""
    llm = FakeLlm([PlanProposal(tokens_used=1, candidate={"steps": [{"kind": "tool"}]})])
    mcp = FakeMcpClient()
    sandbox = FakeSandbox()

    result = run_hybrid_agent(
        "malformed",
        HybridContext(
            llm=llm,
            sandbox=sandbox,
            mcp=mcp,
            budget_tokens=100_000,
            max_iter=1,
            reflections_path=str(reflections_path),
        ),
    )

    assert result.ok is False
    assert result.reason == "iteration-cap"
    assert mcp.calls == []
    assert sandbox.calls == []
    assert result.trace[0]["rejected"] == "step-shape"
