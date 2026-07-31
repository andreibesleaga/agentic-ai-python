"""The sandbox rule, unit-tested — the security teaching point of this example.

`resolve_in_sandbox` is pure: give it a root and a path string and it either
returns a path provably inside the root, or raises. Everything below runs
against a real `tmp_path` (real files, real symlinks) because path containment
is exactly the kind of rule that looks right in a mock and fails on a symlink.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fs_mcp import SandboxError, resolve_in_sandbox


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    root = tmp_path / "workspace"
    (root / "sub").mkdir(parents=True)
    (root / "notes.md").write_text("buy milk\n", encoding="utf-8")
    (root / "sub" / "deep.txt").write_text("deep\n", encoding="utf-8")
    (tmp_path / "escape.txt").write_text("secret\n", encoding="utf-8")
    return root


# ── accepted: everything genuinely inside the root ───────────────────────────


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("notes.md", "notes.md"),
        ("./notes.md", "notes.md"),
        ("sub/deep.txt", "sub/deep.txt"),
        ("sub/../notes.md", "notes.md"),  # traversal that stays inside is fine
        (".", ""),
    ],
)
def test_relative_paths_are_anchored_to_the_workspace(
    workspace: Path, path: str, expected: str
) -> None:
    resolved = resolve_in_sandbox(workspace, path)
    assert resolved == (workspace / expected).resolve()


def test_an_absolute_path_inside_the_root_is_accepted(workspace: Path) -> None:
    inside = workspace / "notes.md"
    assert resolve_in_sandbox(workspace, str(inside)) == inside.resolve()


def test_a_missing_file_inside_the_root_is_not_a_sandbox_error(workspace: Path) -> None:
    # Containment is decided on the path, not on the file existing; "does it
    # exist" is the caller's business and produces a different error.
    assert resolve_in_sandbox(workspace, "nope.md") == (workspace / "nope.md").resolve()


# ── rejected: every way out of the root ──────────────────────────────────────


@pytest.mark.parametrize(
    "path",
    [
        "../escape.txt",
        "sub/../../escape.txt",
        "../../etc/passwd",
        "/etc/passwd",
        "/",
    ],
)
def test_traversal_and_absolute_escapes_are_rejected(workspace: Path, path: str) -> None:
    with pytest.raises(SandboxError, match="Access denied"):
        resolve_in_sandbox(workspace, path)


def test_a_symlink_pointing_out_of_the_workspace_is_rejected(workspace: Path) -> None:
    # The classic bypass: the path has no ".." in it and starts inside the
    # root, but resolving it lands outside. `Path.resolve()` follows the link,
    # which is why the containment check is done on the resolved path.
    link = workspace / "innocent.txt"
    link.symlink_to(workspace.parent / "escape.txt")

    with pytest.raises(SandboxError, match="Access denied"):
        resolve_in_sandbox(workspace, "innocent.txt")


def test_a_symlinked_directory_pointing_out_is_rejected(workspace: Path) -> None:
    link = workspace / "elsewhere"
    link.symlink_to(workspace.parent)

    with pytest.raises(SandboxError, match="Access denied"):
        resolve_in_sandbox(workspace, "elsewhere/escape.txt")


def test_a_symlink_that_stays_inside_the_workspace_is_allowed(workspace: Path) -> None:
    link = workspace / "alias.md"
    link.symlink_to(workspace / "notes.md")

    assert resolve_in_sandbox(workspace, "alias.md") == (workspace / "notes.md").resolve()


def test_a_sibling_directory_with_the_same_prefix_is_not_inside(tmp_path: Path) -> None:
    # `/tmp/ws-evil` starts with the string `/tmp/ws`, but it is not under it.
    # A prefix comparison on strings would let this through; path containment
    # does not.
    root = tmp_path / "ws"
    root.mkdir()
    (tmp_path / "ws-evil").mkdir()

    with pytest.raises(SandboxError, match="Access denied"):
        resolve_in_sandbox(root, str(tmp_path / "ws-evil" / "loot.txt"))
