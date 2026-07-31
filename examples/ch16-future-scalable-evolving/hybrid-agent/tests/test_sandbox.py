"""`LocalSandbox` behaviour — including the parts that are deliberately unsafe.

The TypeScript suite pins the `KubernetesSandbox` host-shell-escape fix; that
implementation is out of scope for this port, so these cases pin what
`LocalSandbox` actually promises instead: a working directory, a timeout,
failures as values — and *no isolation at all*, which is the point the book
makes about it.

Every command runs `sys.executable`, never a shell utility that might be
missing on the host running the suite.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from sandbox import LocalSandbox


def _python(snippet: str) -> str:
    """A shell command that runs one line of Python with this interpreter."""
    return f'"{sys.executable}" -c "{snippet}"'


def test_captures_stdout_and_a_zero_exit_code() -> None:
    sandbox = LocalSandbox()
    try:
        result = sandbox.exec(_python("print('hello')"))
    finally:
        sandbox.close()

    assert result.exit_code == 0
    assert result.stdout.strip() == "hello"
    assert result.tokens_used == 0


def test_a_failing_command_returns_a_result_instead_of_raising() -> None:
    sandbox = LocalSandbox()
    try:
        result = sandbox.exec(_python("import sys; sys.stderr.write('boom'); sys.exit(3)"))
    finally:
        sandbox.close()

    assert result.exit_code == 3
    assert "boom" in result.stderr


def test_commands_run_inside_the_sandbox_directory_which_close_removes() -> None:
    sandbox = LocalSandbox()
    try:
        result = sandbox.exec(_python("import os; print(os.getcwd())"))
        cwd = Path(result.stdout.strip())
        assert cwd.is_dir()
        assert cwd.name.startswith("hybrid-agent-")
        # The command's cwd is the sandbox dir, not the repo.
        assert cwd != Path(os.getcwd())
    finally:
        sandbox.close()

    assert not cwd.exists()
    sandbox.close()  # idempotent


def test_a_hanging_command_times_out_into_a_failed_result() -> None:
    sandbox = LocalSandbox(timeout_seconds=0.5)
    try:
        result = sandbox.exec(_python("import time; time.sleep(30)"))
    finally:
        sandbox.close()

    assert result.exit_code == 1
    assert "timed out" in result.stderr


def test_the_shell_is_unhardened_on_purpose() -> None:
    """This is the teaching point, not a bug.

    `LocalSandbox` hands the command to the host shell, so shell metacharacters
    are interpreted and the process runs with the caller's own privileges. It
    is in the book as an example of what *not* to ship; the isolation story is
    a pod per execution.
    """
    sandbox = LocalSandbox()
    try:
        result = sandbox.exec(_python("print('first')") + " && " + _python("print('second')"))
    finally:
        sandbox.close()

    assert result.exit_code == 0
    assert result.stdout.split() == ["first", "second"]
