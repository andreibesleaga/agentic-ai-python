"""Ch16 §16.7 — the sandbox seam.

The manuscript calls ``ctx.sandbox.shell.exec({ command })`` against the
Kubernetes Agent Sandbox CRDs. This Python port keeps the seam (a typed
:class:`AgentSandbox` protocol the orchestrator depends on) but ships only the
local implementation — the Kubernetes tier is out of scope here.

SECURITY — READ THIS BEFORE COPYING ANYTHING BELOW
--------------------------------------------------
:class:`LocalSandbox` is **intentionally unhardened**, and the book calls it
out as a teaching example of what *not* to ship. It runs the model's command
through the host shell, as the user who started the process, with the host's
network, environment and file system. The only things it changes are the
working directory (a throwaway temp dir) and a wall-clock timeout. A model
that emits ``rm -rf ~`` gets exactly what it asked for.

It exists so the demo runs on any laptop with no cluster. The isolation story
of §16.7 is the *other* implementation — a pod per execution — and swapping it
in is one constructor call, because the orchestrator only ever sees this
protocol.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Protocol

DEFAULT_TIMEOUT_SECONDS = 15.0


@dataclass(frozen=True)
class SandboxExecResult:
    """Result of one sandboxed command.

    ``tokens_used`` is always 0 for a sandbox — running a command burns no LLM
    tokens — but the orchestrator's budget meter sums the field over every
    step, so the contract carries it.
    """

    stdout: str
    stderr: str
    exit_code: int
    tokens_used: int = 0


class AgentSandbox(Protocol):
    """What the orchestrator needs from a sandbox, and nothing more."""

    def exec(self, command: str) -> SandboxExecResult: ...


class LocalSandbox:
    """Runs commands through the host shell inside a per-run temp directory.

    No isolation beyond the working directory and the timeout — see the module
    docstring. Production deployments must run each command in its own pod;
    that is what §16.7 is about.
    """

    def __init__(self, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS) -> None:
        self._timeout_seconds = timeout_seconds
        self._dir: str | None = None

    def exec(self, command: str) -> SandboxExecResult:
        """Execute ``command`` and return the outcome as a value.

        A non-zero exit is data, not an exception: the orchestrator records it
        in the trace and the model gets to see what went wrong next iteration.
        """
        if self._dir is None:
            self._dir = tempfile.mkdtemp(prefix="hybrid-agent-")

        try:
            # shell=True is the unhardened part, on purpose — see the module
            # docstring. Do not copy this into anything that faces a real model.
            completed = subprocess.run(
                command,
                shell=True,
                cwd=self._dir,
                capture_output=True,
                text=True,
                timeout=self._timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            return SandboxExecResult(
                stdout=exc.stdout or "",
                stderr=f"timed out after {self._timeout_seconds}s",
                exit_code=1,
            )

        return SandboxExecResult(
            stdout=completed.stdout,
            stderr=completed.stderr,
            exit_code=completed.returncode,
        )

    def close(self) -> None:
        """Remove the temp directory. Safe to call twice."""
        if self._dir is not None:
            shutil.rmtree(self._dir, ignore_errors=True)
            self._dir = None
