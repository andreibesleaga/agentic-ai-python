"""Test doubles for `run_hybrid_agent`'s three injected collaborators.

The orchestrator takes everything through `HybridContext`, so tests build
these fakes and hand them over directly — no module mocking anywhere.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from llm import PlanProposal
from sandbox import SandboxExecResult

OK_RESULT = SandboxExecResult(stdout="ok", stderr="", exit_code=0, tokens_used=0)


class FakeSandbox:
    """Records every command and returns a canned result."""

    def __init__(self, result: SandboxExecResult = OK_RESULT) -> None:
        self.calls: list[str] = []
        self._result = result

    def exec(self, command: str) -> SandboxExecResult:
        self.calls.append(command)
        return self._result


@dataclass(frozen=True)
class FakeMcpCall:
    name: str
    args: dict[str, Any]


class FakeMcpClient:
    """Records every tool call and returns a canned payload."""

    def __init__(self, result: dict[str, Any] | None = None) -> None:
        self.calls: list[FakeMcpCall] = []
        self._result = {"rows": []} if result is None else result

    def call_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(FakeMcpCall(name=name, args=args))
        return self._result


class FakeLlm:
    """Replays a fixed list of proposals, repeating the last one forever."""

    live = False

    def __init__(self, proposals: list[PlanProposal]) -> None:
        self.calls: list[tuple[str, object | None]] = []
        self._proposals = proposals
        self._index = 0

    def propose(self, goal: str, prior: object | None = None) -> PlanProposal:
        self.calls.append((goal, prior))
        if not self._proposals:
            return PlanProposal(tokens_used=0, candidate={})
        proposal = self._proposals[min(self._index, len(self._proposals) - 1)]
        self._index += 1
        return proposal
