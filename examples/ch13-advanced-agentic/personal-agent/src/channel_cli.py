"""CLI channel adapter (ch13).

The "structurally identical second channel" the manuscript names: it produces
the same :class:`ChannelMessage` the Telegram adapter does, so the orchestrator
cannot tell them apart — which is what lets the whole agent be exercised
end-to-end in the test suite with no external token.

Port of `src/channel-cli.ts`. Node's `readline` fired queued `line` events
concurrently and needed a promise chain to keep them ordered; an `await` in a
loop is ordered by construction, so that machinery is simply gone.

Both streams are parameters, so a test drives the channel with `StringIO`.
"""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Awaitable, Callable
from typing import TextIO

from agent_types import ChannelMessage
from pairing import CLI_FROM_ID

ChannelHandler = Callable[[ChannelMessage], Awaitable[None]]

PROMPT = "> "
SESSION_ID = "cli-1"


def _make_reply(out: TextIO) -> Callable[[str], Awaitable[None]]:
    async def reply(text: str) -> None:
        out.write(text + "\n")
        out.flush()

    return reply


async def run_cli_channel(
    handle: ChannelHandler,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
) -> None:
    """Read one prompt per line until end-of-input, answering each in turn.

    `readline` is run on a worker thread so a blocking terminal read never
    stalls the event loop the Telegram adapter is polling on.
    """
    source = stdin if stdin is not None else sys.stdin
    sink = stdout if stdout is not None else sys.stdout
    reply = _make_reply(sink)
    interactive = sink.isatty()

    while True:
        if interactive:
            sink.write(PROMPT)
            sink.flush()
        line = await asyncio.to_thread(source.readline)
        if line == "":  # end of input: piped stdin drained, or Ctrl-D
            break
        text = line.strip()
        if not text:
            continue
        await handle(
            ChannelMessage(
                from_id=CLI_FROM_ID,
                channel="cli",
                session_id=SESSION_ID,
                text=text,
                reply=reply,
            )
        )
