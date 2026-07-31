"""Operator-side pairing CLI (ch13) — the local equivalent of the manuscript's
`openclaw pairing approve <channel> <code>`.

    uv run python .../src/pair_cli.py list
    uv run python .../src/pair_cli.py approve telegram 123456789
    uv run python .../src/pair_cli.py approve-code AB12CD
    uv run python .../src/pair_cli.py revoke telegram 123456789

Writes to the same `pairing.json` the running agent reads (`PAIRING_FILE`
overrides the path), so an approval takes effect on the sender's next message
without restarting anything. Port of `src/pair-cli.ts`.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path

from agent_types import Channel
from pairing import PairingManager

USAGE = (
    "Commands: list | approve <channel> <fromId> | approve-code <CODE> "
    "| revoke <channel> <fromId>"
)

Command = Callable[[PairingManager, list[str]], int]


def _channel(value: str) -> Channel | None:
    return value if value in ("telegram", "cli") else None


def cmd_list(manager: PairingManager, _args: list[str]) -> int:
    file = manager.load()
    print(f"Approved ({len(file.approved)}):")
    for key in file.approved:
        print(f"  {key}")
    print(f"Pending ({len(file.pending)}):")
    for code, pending in file.pending.items():
        print(f"  {code}  ->  {pending.channel}:{pending.from_id}")
    return 0


def cmd_approve(manager: PairingManager, args: list[str]) -> int:
    channel = _channel(args[0]) if len(args) == 2 else None
    if channel is None:
        print("usage: pair_cli.py approve <telegram|cli> <fromId>", file=sys.stderr)
        return 2
    manager.approve(channel, args[1])
    print(f"Approved {channel}:{args[1]}")
    return 0


def cmd_approve_code(manager: PairingManager, args: list[str]) -> int:
    if len(args) != 1:
        print("usage: pair_cli.py approve-code <CODE>", file=sys.stderr)
        return 2
    code = args[0]
    pending = manager.approve_by_code(code)
    if pending is None:
        print(f"Unknown pairing code: {code}", file=sys.stderr)
        return 1
    print(f"Approved {pending.channel}:{pending.from_id} via code {code}")
    return 0


def cmd_revoke(manager: PairingManager, args: list[str]) -> int:
    channel = _channel(args[0]) if len(args) == 2 else None
    if channel is None:
        print("usage: pair_cli.py revoke <telegram|cli> <fromId>", file=sys.stderr)
        return 2
    manager.revoke(channel, args[1])
    print(f"Revoked {channel}:{args[1]}")
    return 0


COMMANDS: dict[str, Command] = {
    "list": cmd_list,
    "approve": cmd_approve,
    "approve-code": cmd_approve_code,
    "revoke": cmd_revoke,
}


def default_pairing_file() -> Path:
    example_dir = Path(__file__).resolve().parent.parent
    return Path(os.environ.get("PAIRING_FILE") or example_dir / "pairing.json")


def main(argv: list[str], manager: PairingManager | None = None) -> int:
    if len(argv) < 2:
        print(USAGE, file=sys.stderr)
        return 2
    command = COMMANDS.get(argv[1])
    if command is None:
        print(USAGE, file=sys.stderr)
        return 2
    return command(manager or PairingManager(default_pairing_file()), argv[2:])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
