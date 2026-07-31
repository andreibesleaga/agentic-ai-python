"""Port of `tests/unit/file-audit-logger.test.ts`.

Every logger here writes into pytest's `tmp_path`; nothing in this suite may
touch the repository tree. The clock is frozen, so `timestamp` — and therefore
the hash chain — is asserted exactly.
"""

from __future__ import annotations

import json
import os
from hashlib import sha256
from pathlib import Path

from domain.audit_logger import AuditInput
from fakes import FrozenTimeSource
from infrastructure.file_audit_logger import (
    GENESIS_HASH,
    FileAuditLogger,
    canonical_json,
    compute_entry_hash,
)

FORWARDED = AuditInput(agent_id="a1", action="forwarded", model="gpt-4o", policy_violations=[])


def read_entries(log_path: Path) -> list[dict]:
    lines = log_path.read_text(encoding="utf-8").strip().split("\n")
    return [json.loads(line) for line in lines]


def test_creates_a_log_entry_with_all_required_fields(tmp_path: Path) -> None:
    logger = FileAuditLogger(str(tmp_path / "audit.jsonl"), FrozenTimeSource())
    entry = logger.log(
        AuditInput(
            agent_id="agent-001",
            action="forwarded",
            model="gpt-4o",
            policy_violations=[],
        ),
        '{"model":"gpt-4o"}',
    )

    assert entry.id
    assert entry.timestamp == "2026-01-01T00:00:00.000Z"
    assert entry.agent_id == "agent-001"
    assert entry.action == "forwarded"
    assert entry.request_hash
    assert entry.entry_hash
    assert entry.previous_hash == GENESIS_HASH


def test_writes_jsonl_to_file(tmp_path: Path) -> None:
    log_path = tmp_path / "audit.jsonl"
    FileAuditLogger(str(log_path), FrozenTimeSource()).log(FORWARDED, "body1")

    assert read_entries(log_path)[0]["agentId"] == "a1"


def test_creates_the_audit_file_with_owner_only_permissions(tmp_path: Path) -> None:
    log_path = tmp_path / "audit.jsonl"
    FileAuditLogger(str(log_path), FrozenTimeSource()).log(FORWARDED, "body1")

    assert os.stat(log_path).st_mode & 0o777 == 0o600


def test_chains_hashes_second_entry_references_first(tmp_path: Path) -> None:
    logger = FileAuditLogger(str(tmp_path / "audit.jsonl"), FrozenTimeSource())
    first = logger.log(FORWARDED, "body1")
    second = logger.log(
        AuditInput(
            agent_id="a2",
            action="blocked",
            model="gpt-4o",
            reason="PII",
            policy_violations=["PII"],
        ),
        "body2",
    )

    assert second.previous_hash == first.entry_hash


def test_recovers_chain_head_from_existing_file(tmp_path: Path) -> None:
    log_path = str(tmp_path / "audit.jsonl")
    entry = FileAuditLogger(log_path, FrozenTimeSource()).log(FORWARDED, "body")

    # A new instance simulates a restart.
    next_entry = FileAuditLogger(log_path, FrozenTimeSource()).log(
        AuditInput(agent_id="a2", action="forwarded", model="gpt-4o", policy_violations=[]),
        "body2",
    )

    assert next_entry.previous_hash == entry.entry_hash


def test_starts_with_zero_hash_for_non_existent_file(tmp_path: Path) -> None:
    logger = FileAuditLogger(str(tmp_path / "new.jsonl"), FrozenTimeSource())
    assert logger.log(FORWARDED, "body").previous_hash == GENESIS_HASH


def test_logs_blocked_entries_with_reason_and_violations(tmp_path: Path) -> None:
    logger = FileAuditLogger(str(tmp_path / "audit.jsonl"), FrozenTimeSource())
    entry = logger.log(
        AuditInput(
            agent_id="a1",
            action="blocked",
            model="gpt-4o",
            reason="PII detected: [email]",
            policy_violations=["PII detected: [email]"],
        ),
        "body",
    )

    assert entry.action == "blocked"
    assert entry.reason == "PII detected: [email]"
    assert entry.policy_violations == ["PII detected: [email]"]


def test_starts_a_fresh_chain_when_the_last_line_is_corrupt(tmp_path: Path) -> None:
    log_path = tmp_path / "audit.jsonl"
    log_path.write_text("not json at all\n", encoding="utf-8")

    logger = FileAuditLogger(str(log_path), FrozenTimeSource())
    assert logger.log(FORWARDED, "body").previous_hash == GENESIS_HASH


def test_on_disk_field_names_keep_the_typescript_spelling(tmp_path: Path) -> None:
    log_path = tmp_path / "audit.jsonl"
    FileAuditLogger(str(log_path), FrozenTimeSource()).log(FORWARDED, "body")

    record = read_entries(log_path)[0]
    assert list(record) == [
        "id",
        "timestamp",
        "agentId",
        "action",
        "model",
        "policyViolations",
        "requestHash",
        "previousHash",
        "entryHash",
    ]


def test_optional_fields_are_omitted_rather_than_written_as_null(tmp_path: Path) -> None:
    """`JSON.stringify` drops `undefined`; `exclude_none` is how we match it."""
    log_path = tmp_path / "audit.jsonl"
    FileAuditLogger(str(log_path), FrozenTimeSource()).log(FORWARDED, "body")

    record = read_entries(log_path)[0]
    assert "reason" not in record
    assert "tokenCount" not in record


def test_the_written_line_verifies_against_a_recomputed_hash(tmp_path: Path) -> None:
    """The tamper check an auditor would run: rehash the line, compare the link."""
    log_path = tmp_path / "audit.jsonl"
    logger = FileAuditLogger(str(log_path), FrozenTimeSource())
    logger.log(FORWARDED, "body1")
    logger.log(FORWARDED, "body2")

    previous = GENESIS_HASH
    for record in read_entries(log_path):
        assert record["previousHash"] == previous
        unsigned = dict(record, entryHash="")
        expected = sha256(canonical_json(unsigned).encode("utf-8")).hexdigest()
        assert record["entryHash"] == expected
        previous = record["entryHash"]


def test_compute_entry_hash_ignores_the_existing_entry_hash(tmp_path: Path) -> None:
    logger = FileAuditLogger(str(tmp_path / "audit.jsonl"), FrozenTimeSource())
    entry = logger.log(FORWARDED, "body")
    assert compute_entry_hash(entry) == entry.entry_hash


def test_canonical_json_matches_javascript_json_stringify() -> None:
    assert canonical_json({"a": 1, "b": "é"}) == '{"a":1,"b":"é"}'
