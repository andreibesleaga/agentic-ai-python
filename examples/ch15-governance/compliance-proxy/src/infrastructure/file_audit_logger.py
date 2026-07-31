"""Tamper-evident audit log. Port of `src/infrastructure/file-audit-logger.ts`.

Append-only JSONL with a SHA-256 hash chain: every entry's `previousHash` is
the previous entry's `entryHash`, so deleting or editing any line breaks the
chain from that point on and the tampering is detectable without a database.
This is the EU AI Act Art. 12 record-keeping requirement at its smallest.

Two things are injected rather than reached for: the file path (tests point it
at a `tmp_path`, never the repo tree) and the wall clock (tests freeze it, so
`timestamp` is asserted exactly).
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import UTC, datetime

from domain.audit_logger import AuditInput
from domain.types import AuditEntry, TimeSource

GENESIS_HASH = "0" * 64
AUDIT_FILE_MODE = 0o600


def canonical_json(value: object) -> str:
    """Serialise exactly like JavaScript's `JSON.stringify`.

    No whitespace between tokens, no `\\uXXXX` escaping of non-ASCII text. The
    hash chain and the body forwarded upstream are both built from this, so a
    record written by the TypeScript proxy hashes identically here.
    """
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(data: str) -> str:
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def utc_now() -> datetime:
    return datetime.now(UTC)


def iso_millis(moment: datetime) -> str:
    """`2026-07-30T09:15:00.000Z` — the format JavaScript's `toISOString` emits."""
    return f"{moment.strftime('%Y-%m-%dT%H:%M:%S')}.{moment.microsecond // 1000:03d}Z"


class FileAuditLogger:
    def __init__(self, file_path: str, now: TimeSource = utc_now) -> None:
        self.file_path = file_path
        self.now = now
        self.previous_hash = self._recover_chain_head()

    def log(self, entry: AuditInput, request_body: str) -> AuditEntry:
        record = AuditEntry(
            id=str(uuid.uuid4()),
            timestamp=iso_millis(self.now()),
            agent_id=entry.agent_id,
            action=entry.action,
            reason=entry.reason,
            model=entry.model,
            token_count=entry.token_count,
            policy_violations=entry.policy_violations,
            request_hash=sha256_hex(request_body),
            previous_hash=self.previous_hash,
            entry_hash="",
        )
        record.entry_hash = compute_entry_hash(record)
        self.previous_hash = record.entry_hash

        self._append(canonical_json(serialise_entry(record)) + "\n")
        return record

    def _append(self, line: str) -> None:
        # `os.open` is what lets us set 0600 *at creation time*; the plain
        # `open()` builtin would leave the log world-readable until chmod.
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        descriptor = os.open(self.file_path, flags, AUDIT_FILE_MODE)
        with os.fdopen(descriptor, "a", encoding="utf-8") as handle:
            handle.write(line)

    def _recover_chain_head(self) -> str:
        """Resume the chain after a restart, or start a fresh one."""
        if not os.path.exists(self.file_path):
            return GENESIS_HASH

        with open(self.file_path, encoding="utf-8") as handle:
            content = handle.read().strip()
        if not content:
            return GENESIS_HASH

        try:
            return str(json.loads(content.split("\n")[-1])["entryHash"])
        except (ValueError, KeyError):
            return GENESIS_HASH


def serialise_entry(entry: AuditEntry) -> dict[str, object]:
    """The on-disk shape: TypeScript key names, TypeScript key order, no nulls."""
    return entry.model_dump(by_alias=True, exclude_none=True)


def compute_entry_hash(entry: AuditEntry) -> str:
    """Hash the entry with its own `entryHash` blanked — the chain link."""
    payload = serialise_entry(entry)
    payload["entryHash"] = ""
    return sha256_hex(canonical_json(payload))
