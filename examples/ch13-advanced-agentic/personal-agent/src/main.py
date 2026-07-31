"""Entry point (ch13 personal-agent).

Reads configuration once, builds every collaborator, starts the channels, and
gets out of the way — all the decisions live in the modules it wires together.

    uv run python examples/ch13-advanced-agentic/personal-agent/src/main.py

Keyless by default: with no `ANTHROPIC_API_KEY` the LLM seam serves a scripted
two-turn trace, and with no `TELEGRAM_BOT_TOKEN` the CLI channel is the only one
registered. Piped stdin runs to end-of-input and exits 0.
"""

from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from agent_types import AgentResult, ChannelMessage
from budget import BudgetOptions, budget_from_env
from channel_cli import ChannelHandler, run_cli_channel
from channel_telegram import INSTALL_HINT, load_telegram_ext, run_telegram_channel
from fs_client import FileReader, connect_fs_client
from llm import Llm, make_llm
from orchestrator import OrchestratorDeps, run
from pairing import PairingManager, ensure_cli_approved
from telemetry import Telemetry

EXAMPLE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_AGENT_HOME = EXAMPLE_DIR / "agent-home"
DEFAULT_PAIRING_FILE = EXAMPLE_DIR / "pairing.json"


@dataclass(frozen=True)
class Config:
    """Everything read from the environment, read exactly once, at the edge."""

    agent_home: Path
    pairing_file: Path
    telegram_token: str
    budget_options: BudgetOptions

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> Config:
        return cls(
            agent_home=Path(env.get("AGENT_HOME") or DEFAULT_AGENT_HOME),
            pairing_file=Path(env.get("PAIRING_FILE") or DEFAULT_PAIRING_FILE),
            telegram_token=env.get("TELEGRAM_BOT_TOKEN", ""),
            budget_options=budget_from_env(env),
        )


def format_reply(result: AgentResult) -> str:
    """One place decides what a refusal looks like on every channel."""
    if result.ok:
        return result.output
    detail = f" {result.detail}" if result.detail else ""
    return f"Sorry — {result.reason}.{detail}"


def make_handler(
    llm: Llm,
    files: FileReader,
    pairing: PairingManager,
    options: BudgetOptions,
) -> ChannelHandler:
    """Bind the long-lived collaborators; each message gets a fresh trace."""

    async def handle(msg: ChannelMessage) -> None:
        deps = OrchestratorDeps(
            llm=llm,
            files=files,
            pairing=pairing,
            telemetry=Telemetry(),
            budget_options=options,
        )
        await msg.reply(format_reply(await run(msg, deps)))

    return handle


def start_telegram(token: str, handle: ChannelHandler) -> asyncio.Task[None] | None:
    """Start long polling in the background, or say why we did not.

    Two independent reasons to run CLI-only, and the operator is told which:
    no token configured, or the optional extra not installed.
    """
    if not token:
        print(
            "[telegram] TELEGRAM_BOT_TOKEN not set — Telegram disabled, CLI still active.",
            file=sys.stderr,
        )
        return None
    if load_telegram_ext() is None:
        print(f"[telegram] {INSTALL_HINT} CLI still active.", file=sys.stderr)
        return None
    print("[telegram] starting long-polling…", file=sys.stderr)
    return asyncio.create_task(run_telegram_channel(token, handle))


async def _stop(task: asyncio.Task[None] | None) -> None:
    """Cancel the polling task and let its shutdown hooks finish."""
    if task is None:
        return
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


async def main_async(config: Config) -> int:
    pairing = PairingManager(config.pairing_file)
    ensure_cli_approved(pairing)

    # The MCP client owns the server subprocess; leaving this block kills it.
    async with connect_fs_client(config.agent_home) as files:
        handle = make_handler(make_llm(), files, pairing, config.budget_options)
        telegram = start_telegram(config.telegram_token, handle)
        try:
            await run_cli_channel(handle)
        finally:
            await _stop(telegram)
    return 0


def main() -> int:
    config = Config.from_env()
    if not config.agent_home.is_dir():
        print(f"[fatal] AGENT_HOME is not a directory: {config.agent_home}", file=sys.stderr)
        return 1
    return asyncio.run(main_async(config))


if __name__ == "__main__":
    raise SystemExit(main())
