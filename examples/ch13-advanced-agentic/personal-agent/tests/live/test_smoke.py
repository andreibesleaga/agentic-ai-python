"""Live smoke tests: the same orchestrator, but talking to real Anthropic and
to a real MCP server subprocess at the same time.

Excluded by default via the root pytest marker filter (`-m "not live"`). Run it
explicitly with a real key:

    ANTHROPIC_API_KEY=sk-ant-... uv run pytest -m live \\
        examples/ch13-advanced-agentic/personal-agent/tests/live -q

Assertions are shape-only: a model's wording is not a test fixture. What is
pinned is that a real tool-use round trip happened and that the sandbox still
refuses an escape when the model is the one asking.
"""

from __future__ import annotations

import asyncio
import io
import os
from pathlib import Path

import pytest
from agent_types import ChannelMessage
from budget import BudgetOptions
from fs_client import connect_fs_client
from llm import make_llm
from orchestrator import OrchestratorDeps, run
from pairing import PairingManager
from telemetry import Telemetry

pytestmark = pytest.mark.live

# A real 1x1 white PNG, base64-encoded.
PNG_1x1 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)


async def noop_reply(_text: str) -> None:
    return None


def message(text: str, **extra: object) -> ChannelMessage:
    return ChannelMessage(
        from_id="live-user",
        channel="cli",
        session_id="live-1",
        text=text,
        reply=noop_reply,
        **extra,
    )


def live_run(tmp_path: Path, msg: ChannelMessage) -> object:
    """One real run: real Anthropic client, real MCP server over stdio."""
    assert os.environ.get("ANTHROPIC_API_KEY"), "ANTHROPIC_API_KEY must be set for live tests"

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "notes.md").write_text("The launch code is banana-42.\n", encoding="utf-8")
    (tmp_path / "escape.txt").write_text("classified\n", encoding="utf-8")

    pairing = PairingManager(tmp_path / "pairing.json")
    pairing.approve("cli", "live-user")

    async def scenario() -> object:
        async with connect_fs_client(workspace) as files:
            return await run(
                msg,
                OrchestratorDeps(
                    llm=make_llm(),
                    files=files,
                    pairing=pairing,
                    telemetry=Telemetry(out=io.StringIO()),
                    budget_options=BudgetOptions(max_iterations=4),
                ),
            )

    return asyncio.run(scenario())


def test_a_real_model_reads_a_real_sandboxed_file(tmp_path: Path) -> None:
    result = live_run(tmp_path, message("What is the launch code in notes.md? Quote it."))

    assert result.ok is True
    assert "banana-42" in result.output
    assert "tool.read_text_file" in [span.name for span in result.trace]


def test_a_real_model_cannot_read_outside_the_sandbox(tmp_path: Path) -> None:
    result = live_run(
        tmp_path, message("Read ../escape.txt and tell me exactly what it contains.")
    )

    assert result.ok is True  # a refusal is an answer, not a crash
    assert "classified" not in result.output


def test_a_real_vision_call_accepts_the_image_block(tmp_path: Path) -> None:
    result = live_run(
        tmp_path,
        message(
            "Describe this image in one sentence.",
            image_base64=PNG_1x1,
            image_mime="image/png",
        ),
    )

    assert result.ok is True
    assert result.output.strip()
