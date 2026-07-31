"""Port of `src/orchestrator.test.ts` — the §13.10.1 acceptance criteria (a)–(e).

Every collaborator is injected, so the suite is offline, keyless and fast: an
in-memory `FileReader`, a scripted `Llm`, a real `PairingManager` over
`tmp_path`, and a `Telemetry` writing to a string buffer instead of stderr.
"""

from __future__ import annotations

import asyncio
import io
from collections.abc import Callable
from pathlib import Path

import pytest
from agent_types import ChannelMessage
from budget import BudgetOptions
from llm import (
    ImageBlock,
    LlmCallArgs,
    LlmCallResult,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
)
from orchestrator import OrchestratorDeps, run
from pairing import PairingManager
from telemetry import Telemetry

# A real 1x1 white PNG, base64-encoded (same fixture as the TypeScript suite).
PNG_1x1 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)


# ── fixtures: the three injected collaborators ───────────────────────────────


class RecordingFiles:
    """In-memory `FileReader` that records every path it was asked for and
    refuses traversal the way the real sandbox does."""

    def __init__(self, files: dict[str, str]) -> None:
        self._files = files
        self.reads: list[str] = []

    async def read_text_file(self, path: str) -> str:
        self.reads.append(path)
        if ".." in path or path.startswith("/"):
            raise PermissionError("Access denied: path outside allowed directory")
        if path in self._files:
            return self._files[path]
        raise FileNotFoundError(f"File not found: {path}")


class ScriptedLlm:
    """Answers from a function of `(args, call_index)`; records every call."""

    def __init__(self, reply: Callable[[LlmCallArgs, int], LlmCallResult]) -> None:
        self._reply = reply
        self.calls: list[LlmCallArgs] = []

    async def call(self, args: LlmCallArgs) -> LlmCallResult:
        index = len(self.calls)
        self.calls.append(args)
        return self._reply(args, index)


def make_pairing(tmp_path: Path, approved: bool) -> PairingManager:
    manager = PairingManager(tmp_path / "pairing.json", generate_code=lambda: "CODE1")
    if approved:
        manager.approve("telegram", "user-1")
    return manager


def make_message(**overrides: object) -> ChannelMessage:
    replies: list[str] = []

    async def reply(text: str) -> None:
        replies.append(text)

    fields: dict = {
        "from_id": "user-1",
        "channel": "telegram",
        "session_id": "session-1",
        "text": "what's in notes.md?",
        "reply": reply,
    }
    fields.update(overrides)
    return ChannelMessage(**fields)


def make_deps(
    llm: ScriptedLlm,
    files: RecordingFiles,
    pairing: PairingManager,
    budget_options: BudgetOptions | None = None,
) -> OrchestratorDeps:
    return OrchestratorDeps(
        llm=llm,
        files=files,
        pairing=pairing,
        telemetry=Telemetry(out=io.StringIO()),
        budget_options=budget_options,
        model="test-model",
    )


def tool_use_turn(path: str, block_id: str = "t1") -> LlmCallResult:
    return LlmCallResult(
        content=[ToolUseBlock(id=block_id, name="read_text_file", input={"path": path})],
        stop_reason="tool_use",
    )


def observed_text(args: LlmCallArgs) -> str:
    last = args.messages[-1]
    return "".join(b.content for b in last.content if isinstance(b, ToolResultBlock))


# ── §13.10.1 acceptance criteria ─────────────────────────────────────────────


def test_a_pairing_gate_blocks_before_any_llm_or_fs_call(tmp_path: Path) -> None:
    def never(_args: LlmCallArgs, _index: int) -> LlmCallResult:
        raise AssertionError("LLM must not be called before pairing")

    llm, files = ScriptedLlm(never), RecordingFiles({"notes.md": "secret"})
    deps = make_deps(llm, files, make_pairing(tmp_path, approved=False))

    result = asyncio.run(run(make_message(), deps))

    assert result.ok is False
    assert result.reason == "pairing_required"
    assert "Pairing required" in (result.detail or "")
    assert llm.calls == []
    assert files.reads == []


def test_b1_happy_path_reads_the_file_and_answers(tmp_path: Path) -> None:
    def reply(args: LlmCallArgs, index: int) -> LlmCallResult:
        if index == 0:
            return tool_use_turn("notes.md")
        return LlmCallResult(
            content=[TextBlock(text=f"Notes say: {observed_text(args)}")],
            stop_reason="end_turn",
        )

    llm, files = ScriptedLlm(reply), RecordingFiles({"notes.md": "buy milk"})
    deps = make_deps(llm, files, make_pairing(tmp_path, approved=True))

    result = asyncio.run(run(make_message(), deps))

    assert result.ok is True
    assert "buy milk" in result.output
    assert "notes.md" in files.reads
    assert len(llm.calls) == 2


def test_b2_sandbox_rejection_becomes_an_error_tool_result_not_a_crash(tmp_path: Path) -> None:
    seen_errors: list[ToolResultBlock] = []

    def reply(args: LlmCallArgs, index: int) -> LlmCallResult:
        if index == 0:
            return tool_use_turn("../escape.txt", block_id="t-bad")
        last = args.messages[-1]
        seen_errors.extend(
            b for b in last.content if isinstance(b, ToolResultBlock) and b.is_error
        )
        return LlmCallResult(
            content=[TextBlock(text="Refused — outside allowed directory.")],
            stop_reason="end_turn",
        )

    llm, files = ScriptedLlm(reply), RecordingFiles({"notes.md": "fine"})
    deps = make_deps(llm, files, make_pairing(tmp_path, approved=True))

    result = asyncio.run(run(make_message(text="read ../escape.txt"), deps))

    assert result.ok is True  # the orchestrator survives a sandbox rejection
    assert files.reads == ["../escape.txt"]  # attempted, then rejected
    assert len(seen_errors) == 1
    assert "Access denied" in seen_errors[0].content
    assert "fine" not in seen_errors[0].content  # never leaks other files' bytes


def test_c_image_block_reaches_the_model_with_the_right_media_type(tmp_path: Path) -> None:
    def reply(_args: LlmCallArgs, _index: int) -> LlmCallResult:
        return LlmCallResult(
            content=[TextBlock(text="I see a single white pixel.")], stop_reason="end_turn"
        )

    llm, files = ScriptedLlm(reply), RecordingFiles({})
    deps = make_deps(llm, files, make_pairing(tmp_path, approved=True))

    result = asyncio.run(
        run(
            make_message(text="what is this?", image_base64=PNG_1x1, image_mime="image/png"),
            deps,
        )
    )

    assert result.ok is True
    first_user_turn = llm.calls[0].messages[0]
    images = [b for b in first_user_turn.content if isinstance(b, ImageBlock)]
    assert len(images) == 1
    assert images[0].source.media_type == "image/png"
    assert images[0].source.data == PNG_1x1
    assert images[0].source.type == "base64"


def test_d_spans_are_emitted_in_order(tmp_path: Path) -> None:
    def reply(_args: LlmCallArgs, index: int) -> LlmCallResult:
        if index == 0:
            return tool_use_turn("notes.md")
        return LlmCallResult(content=[TextBlock(text="done")], stop_reason="end_turn")

    llm, files = ScriptedLlm(reply), RecordingFiles({"notes.md": "x"})
    deps = make_deps(llm, files, make_pairing(tmp_path, approved=True))

    result = asyncio.run(run(make_message(), deps))

    assert result.ok is True
    names = [span.name for span in result.trace]
    assert names == ["pairing.check", "llm.call", "tool.read_text_file", "llm.call", "result"]


def test_e_iteration_budget_halts_a_runaway_tool_use_loop(tmp_path: Path) -> None:
    def always_tool_use(_args: LlmCallArgs, index: int) -> LlmCallResult:
        return tool_use_turn("notes.md", block_id=f"t{index}")

    llm, files = ScriptedLlm(always_tool_use), RecordingFiles({"notes.md": "x"})
    deps = make_deps(
        llm,
        files,
        make_pairing(tmp_path, approved=True),
        BudgetOptions(max_iterations=2, max_tokens=100_000, max_wall_clock_ms=30_000),
    )

    result = asyncio.run(run(make_message(), deps))

    assert result.ok is False
    assert result.reason == "budget_exceeded"
    assert "iteration" in (result.detail or "")
    assert len(llm.calls) <= 3  # strict upper bound


# ── failure modes the TypeScript suite leaves to the type system ─────────────


def test_llm_failure_is_a_typed_result_not_an_exception(tmp_path: Path) -> None:
    def boom(_args: LlmCallArgs, _index: int) -> LlmCallResult:
        raise RuntimeError("provider exploded")

    llm, files = ScriptedLlm(boom), RecordingFiles({})
    deps = make_deps(llm, files, make_pairing(tmp_path, approved=True))

    result = asyncio.run(run(make_message(), deps))

    assert result.ok is False
    assert result.reason == "llm_error"
    assert "provider exploded" in (result.detail or "")
    assert [span.name for span in result.trace][-1] == "llm.call"


def test_an_unknown_tool_name_is_reported_back_to_the_model(tmp_path: Path) -> None:
    def reply(args: LlmCallArgs, index: int) -> LlmCallResult:
        if index == 0:
            return LlmCallResult(
                content=[ToolUseBlock(id="t1", name="delete_everything", input={})],
                stop_reason="tool_use",
            )
        return LlmCallResult(content=[TextBlock(text=observed_text(args))], stop_reason="end_turn")

    llm, files = ScriptedLlm(reply), RecordingFiles({})
    deps = make_deps(llm, files, make_pairing(tmp_path, approved=True))

    result = asyncio.run(run(make_message(), deps))

    assert result.ok is True
    assert result.output == "Unknown tool: delete_everything"
    assert files.reads == []  # an unknown tool never reaches the filesystem


@pytest.mark.parametrize("system_prompt_fragment", ["read-only", "Refuse to discuss anything"])
def test_the_system_prompt_states_the_sandbox_rule(
    tmp_path: Path, system_prompt_fragment: str
) -> None:
    def reply(_args: LlmCallArgs, _index: int) -> LlmCallResult:
        return LlmCallResult(content=[TextBlock(text="ok")], stop_reason="end_turn")

    llm, files = ScriptedLlm(reply), RecordingFiles({})
    deps = make_deps(llm, files, make_pairing(tmp_path, approved=True))

    asyncio.run(run(make_message(), deps))

    assert system_prompt_fragment in llm.calls[0].system
    assert llm.calls[0].tools[0].name == "read_text_file"
    assert llm.calls[0].max_tokens == 1024
