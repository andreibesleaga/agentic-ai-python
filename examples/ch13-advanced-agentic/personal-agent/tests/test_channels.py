"""The channel seam: two adapters producing one `ChannelMessage` shape.

The CLI adapter is driven with `StringIO`, so the whole loop — prompt, read,
dispatch, reply, end-of-input — is exercised with no terminal. The Telegram
adapter is tested for the one behaviour that must hold when its optional extra
is *not* installed: import and configure without it, and say so clearly.
"""

from __future__ import annotations

import asyncio
import io

import channel_telegram
import pytest
from agent_types import AgentFailure, AgentOk, ChannelMessage
from channel_cli import PROMPT, SESSION_ID, run_cli_channel
from main import Config, format_reply, start_telegram
from pairing import CLI_FROM_ID

TELEGRAM_INSTALLED = channel_telegram.load_telegram_ext() is not None

# ── CLI adapter ──────────────────────────────────────────────────────────────


class Recorder:
    """A channel handler that echoes and remembers what it was given."""

    def __init__(self) -> None:
        self.messages: list[ChannelMessage] = []

    async def __call__(self, msg: ChannelMessage) -> None:
        self.messages.append(msg)
        await msg.reply(f"echo: {msg.text}")


def drive(text: str) -> tuple[Recorder, str]:
    handler, out = Recorder(), io.StringIO()
    asyncio.run(run_cli_channel(handler, stdin=io.StringIO(text), stdout=out))
    return handler, out.getvalue()


def test_each_line_becomes_one_channel_message() -> None:
    handler, out = drive("first\nsecond\n")

    assert [m.text for m in handler.messages] == ["first", "second"]
    assert out == "echo: first\necho: second\n"


def test_messages_carry_the_cli_identity() -> None:
    handler, _ = drive("hello\n")

    msg = handler.messages[0]
    assert (msg.from_id, msg.channel, msg.session_id) == (CLI_FROM_ID, "cli", SESSION_ID)
    assert msg.image_base64 is None and msg.image_mime is None


def test_blank_lines_are_skipped_and_input_is_trimmed() -> None:
    handler, _ = drive("  padded  \n\n   \nlast\n")
    assert [m.text for m in handler.messages] == ["padded", "last"]


def test_end_of_input_ends_the_loop() -> None:
    handler, out = drive("")
    assert handler.messages == []
    assert out == ""


def test_no_prompt_is_written_when_stdout_is_not_a_terminal() -> None:
    _, out = drive("hi\n")
    assert PROMPT not in out


def test_the_handler_processes_lines_strictly_in_order() -> None:
    order: list[str] = []

    async def slow_handler(msg: ChannelMessage) -> None:
        order.append(f"start:{msg.text}")
        await asyncio.sleep(0)  # yield to the loop; ordering must still hold
        order.append(f"end:{msg.text}")
        await msg.reply("ok")

    asyncio.run(run_cli_channel(slow_handler, stdin=io.StringIO("a\nb\n"), stdout=io.StringIO()))

    assert order == ["start:a", "end:a", "start:b", "end:b"]


# ── Telegram adapter, with the optional extra absent ─────────────────────────


def test_the_module_imports_whether_or_not_the_extra_is_installed() -> None:
    # The `import channel_telegram` at the top of this file already proved the
    # point: the optional dependency is imported lazily, inside a function.
    ext = channel_telegram.load_telegram_ext()
    assert ext is None or hasattr(ext, "Application")


@pytest.mark.skipif(TELEGRAM_INSTALLED, reason="the telegram extra is installed")
def test_running_without_the_extra_raises_an_actionable_error() -> None:
    async def scenario() -> str:
        with pytest.raises(RuntimeError, match="uv sync --extra telegram"):
            await channel_telegram.run_telegram_channel("token", Recorder())
        return "raised"

    assert asyncio.run(scenario()) == "raised"


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("photos/file_1.png", "image/png"),
        ("photos/FILE_1.PNG", "image/png"),
        ("photos/file_2.gif", "image/gif"),
        ("photos/file_3.webp", "image/webp"),
        ("photos/file_4.jpg", "image/jpeg"),
        ("photos/file_5", "image/jpeg"),
        ("", "image/jpeg"),
    ],
)
def test_the_media_type_is_taken_from_the_telegram_file_name(path: str, expected: str) -> None:
    assert channel_telegram.mime_from_path(path) == expected


# ── channel selection at the entry point ─────────────────────────────────────


def test_no_token_means_the_cli_is_the_only_channel(capsys: pytest.CaptureFixture) -> None:
    assert start_telegram("", Recorder()) is None
    assert "TELEGRAM_BOT_TOKEN not set" in capsys.readouterr().err


@pytest.mark.skipif(TELEGRAM_INSTALLED, reason="the telegram extra is installed")
def test_a_token_without_the_extra_still_leaves_the_cli_running(
    capsys: pytest.CaptureFixture,
) -> None:
    assert start_telegram("123:ABC", Recorder()) is None
    assert "uv sync --extra telegram" in capsys.readouterr().err


# ── the entry point's own small decisions ────────────────────────────────────


def test_config_defaults_to_the_shipped_sandbox_fixture() -> None:
    config = Config.from_env({})
    assert config.agent_home.name == "agent-home"
    assert config.agent_home.is_dir()
    assert config.pairing_file.name == "pairing.json"
    assert config.telegram_token == ""


def test_config_reads_every_override() -> None:
    config = Config.from_env(
        {
            "AGENT_HOME": "/tmp/ws",
            "PAIRING_FILE": "/tmp/p.json",
            "TELEGRAM_BOT_TOKEN": "123:ABC",
            "BUDGET_MAX_ITERATIONS": "9",
        }
    )
    assert str(config.agent_home) == "/tmp/ws"
    assert str(config.pairing_file) == "/tmp/p.json"
    assert config.telegram_token == "123:ABC"
    assert config.budget_options.max_iterations == 9


def test_a_refusal_is_rendered_the_same_way_on_every_channel() -> None:
    assert format_reply(AgentOk(output="the answer", trace=[])) == "the answer"
    assert format_reply(AgentFailure(reason="budget_exceeded", trace=[], detail="ran out")) == (
        "Sorry — budget_exceeded. ran out"
    )
    assert format_reply(AgentFailure(reason="llm_error", trace=[])) == "Sorry — llm_error."
