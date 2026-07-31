"""DM-pairing gate (ch13 §13.7.1 / §13.10.1 (a)).

A sender the operator has not approved never reaches the model: the
orchestrator asks `is_approved()` before it spends a single token. Unknown
senders get a short pending code instead, which the operator redeems with
`pair_cli.py`. The allowlist is a JSON file so approvals survive restarts.

Two things are injected rather than reached for: the file path, and the code
generator (production uses `secrets`, tests pass a fixed counter — no test
assertion ever depends on randomness). The on-disk format is byte-compatible
with the TypeScript original's `pairing.json`, including its `fromId` key.
"""

from __future__ import annotations

import json
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from agent_types import Channel

#: The CLI channel always talks to the local operator, under this fixed id.
CLI_FROM_ID = "local-cli"

#: 3 random bytes rendered as 6 uppercase hex characters, as in the TS original.
CODE_BYTES = 3

CodeGenerator = Callable[[], str]


def random_code() -> str:
    return secrets.token_hex(CODE_BYTES).upper()


@dataclass(frozen=True)
class PendingPairing:
    """A code that has been issued to a sender but not yet redeemed."""

    channel: Channel
    from_id: str


@dataclass
class PairingFile:
    """The whole allowlist, as read from (and written back to) disk."""

    approved: dict[str, bool] = field(default_factory=dict)
    pending: dict[str, PendingPairing] = field(default_factory=dict)


def pairing_key(channel: Channel, from_id: str) -> str:
    return f"{channel}:{from_id}"


def _decode(raw: dict) -> PairingFile:
    approved = {k: bool(v) for k, v in (raw.get("approved") or {}).items()}
    pending = {
        code: PendingPairing(channel=value["channel"], from_id=value["fromId"])
        for code, value in (raw.get("pending") or {}).items()
    }
    return PairingFile(approved=approved, pending=pending)


def _encode(file: PairingFile) -> dict:
    return {
        "approved": file.approved,
        "pending": {
            code: {"channel": p.channel, "fromId": p.from_id} for code, p in file.pending.items()
        },
    }


class PairingManager:
    """Reads and writes the allowlist. Every method reloads the file first, so
    an approval made by `pair_cli.py` in another process is picked up at once."""

    def __init__(self, path: Path, generate_code: CodeGenerator = random_code) -> None:
        self.path = path
        self._generate_code = generate_code

    def load(self) -> PairingFile:
        """The current allowlist; an absent file is an empty one, not an error."""
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return PairingFile()
        return _decode(raw)

    def save(self, file: PairingFile) -> None:
        self.path.write_text(json.dumps(_encode(file), indent=2) + "\n", encoding="utf-8")

    def is_approved(self, channel: Channel, from_id: str) -> bool:
        return self.load().approved.get(pairing_key(channel, from_id)) is True

    def request_pairing(self, channel: Channel, from_id: str) -> str:
        """Issue a pending code — or hand back the one this sender already has."""
        file = self.load()
        for code, pending in file.pending.items():
            if pending.channel == channel and pending.from_id == from_id:
                return code

        code = self._generate_code()
        file.pending[code] = PendingPairing(channel=channel, from_id=from_id)
        self.save(file)
        return code

    def approve(self, channel: Channel, from_id: str) -> None:
        """Allow this sender, and sweep away any codes still pending for them."""
        file = self.load()
        file.approved[pairing_key(channel, from_id)] = True
        file.pending = {
            code: pending
            for code, pending in file.pending.items()
            if not (pending.channel == channel and pending.from_id == from_id)
        }
        self.save(file)

    def approve_by_code(self, code: str) -> PendingPairing | None:
        """Redeem a pending code. Returns `None` if it was never issued."""
        file = self.load()
        pending = file.pending.get(code.upper())
        if pending is None:
            return None
        file.approved[pairing_key(pending.channel, pending.from_id)] = True
        del file.pending[code.upper()]
        self.save(file)
        return pending

    def revoke(self, channel: Channel, from_id: str) -> None:
        """Remove an approval. The sender must pair again to be heard."""
        file = self.load()
        file.approved.pop(pairing_key(channel, from_id), None)
        self.save(file)


def ensure_cli_approved(manager: PairingManager) -> None:
    """The local terminal is the operator, so it is approved on boot."""
    if not manager.is_approved("cli", CLI_FROM_ID):
        manager.approve("cli", CLI_FROM_ID)
