"""The pairing gate and its operator CLI.

Pure logic over a real JSON file in `tmp_path`. The code generator is injected,
so the codes are fixed and every assertion is exact — nothing here depends on
randomness or on a clock.
"""

from __future__ import annotations

import json
from pathlib import Path

import pair_cli
import pytest
from pairing import CLI_FROM_ID, PairingManager, PendingPairing, ensure_cli_approved


class Codes:
    """A deterministic stand-in for `secrets.token_hex` — CODE1, CODE2, …"""

    def __init__(self) -> None:
        self.issued = 0

    def __call__(self) -> str:
        self.issued += 1
        return f"CODE{self.issued}"


@pytest.fixture
def manager(tmp_path: Path) -> PairingManager:
    return PairingManager(tmp_path / "pairing.json", generate_code=Codes())


# ── the gate ─────────────────────────────────────────────────────────────────


def test_an_absent_file_is_an_empty_allowlist_not_an_error(manager: PairingManager) -> None:
    assert not manager.path.exists()
    assert manager.is_approved("telegram", "user-1") is False
    assert manager.load().approved == {}


def test_requesting_pairing_issues_a_code_and_persists_it(manager: PairingManager) -> None:
    code = manager.request_pairing("telegram", "user-1")

    assert code == "CODE1"
    assert manager.load().pending == {"CODE1": PendingPairing("telegram", "user-1")}
    assert manager.is_approved("telegram", "user-1") is False  # still not approved


def test_the_same_sender_gets_the_same_code_back(manager: PairingManager) -> None:
    first = manager.request_pairing("telegram", "user-1")
    second = manager.request_pairing("telegram", "user-1")

    assert first == second == "CODE1"
    assert len(manager.load().pending) == 1


def test_different_senders_get_different_codes(manager: PairingManager) -> None:
    assert manager.request_pairing("telegram", "user-1") == "CODE1"
    assert manager.request_pairing("telegram", "user-2") == "CODE2"
    assert manager.request_pairing("cli", "user-1") == "CODE3"


def test_approving_a_sender_sweeps_their_pending_codes(manager: PairingManager) -> None:
    manager.request_pairing("telegram", "user-1")
    manager.request_pairing("telegram", "user-2")

    manager.approve("telegram", "user-1")

    file = manager.load()
    assert file.approved == {"telegram:user-1": True}
    assert file.pending == {"CODE2": PendingPairing("telegram", "user-2")}


def test_a_code_can_be_redeemed_once(manager: PairingManager) -> None:
    code = manager.request_pairing("telegram", "user-1")

    redeemed = manager.approve_by_code(code.lower())  # case-insensitive, as in TS

    assert redeemed == PendingPairing("telegram", "user-1")
    assert manager.is_approved("telegram", "user-1") is True
    assert manager.approve_by_code(code) is None  # consumed


def test_an_unknown_code_is_refused_without_approving_anything(manager: PairingManager) -> None:
    assert manager.approve_by_code("NOPE") is None
    assert manager.load().approved == {}


def test_approval_is_scoped_to_one_channel(manager: PairingManager) -> None:
    manager.approve("telegram", "user-1")
    assert manager.is_approved("telegram", "user-1") is True
    assert manager.is_approved("cli", "user-1") is False


def test_revoking_removes_the_approval(manager: PairingManager) -> None:
    manager.approve("telegram", "user-1")
    manager.revoke("telegram", "user-1")
    assert manager.is_approved("telegram", "user-1") is False


def test_the_local_cli_is_approved_on_boot_and_only_once(manager: PairingManager) -> None:
    ensure_cli_approved(manager)
    ensure_cli_approved(manager)

    assert manager.is_approved("cli", CLI_FROM_ID) is True
    assert manager.load().approved == {f"cli:{CLI_FROM_ID}": True}


def test_the_on_disk_format_matches_the_typescript_original(manager: PairingManager) -> None:
    manager.approve("cli", CLI_FROM_ID)
    manager.request_pairing("telegram", "42")

    raw = json.loads(manager.path.read_text(encoding="utf-8"))

    assert raw == {
        "approved": {"cli:local-cli": True},
        "pending": {"CODE1": {"channel": "telegram", "fromId": "42"}},
    }


def test_an_approval_written_by_another_process_is_seen_immediately(tmp_path: Path) -> None:
    path = tmp_path / "pairing.json"
    agent = PairingManager(path)
    operator = PairingManager(path)  # e.g. pair_cli.py in another terminal

    assert agent.is_approved("telegram", "user-1") is False
    operator.approve("telegram", "user-1")
    assert agent.is_approved("telegram", "user-1") is True


# ── the operator CLI (port of pair-cli.ts) ───────────────────────────────────


def test_cli_approve_then_list(manager: PairingManager, capsys: pytest.CaptureFixture) -> None:
    assert pair_cli.main(["pair", "approve", "telegram", "42"], manager) == 0
    assert manager.is_approved("telegram", "42") is True

    assert pair_cli.main(["pair", "list"], manager) == 0
    out = capsys.readouterr().out
    assert "Approved (1):" in out
    assert "telegram:42" in out


def test_cli_approve_code_consumes_a_pending_code(
    manager: PairingManager, capsys: pytest.CaptureFixture
) -> None:
    code = manager.request_pairing("telegram", "42")

    assert pair_cli.main(["pair", "approve-code", code], manager) == 0
    assert "Approved telegram:42 via code CODE1" in capsys.readouterr().out
    assert manager.is_approved("telegram", "42") is True


def test_cli_approve_code_reports_an_unknown_code(manager: PairingManager) -> None:
    assert pair_cli.main(["pair", "approve-code", "NOPE"], manager) == 1


def test_cli_revoke(manager: PairingManager) -> None:
    manager.approve("telegram", "42")
    assert pair_cli.main(["pair", "revoke", "telegram", "42"], manager) == 0
    assert manager.is_approved("telegram", "42") is False


@pytest.mark.parametrize(
    "argv",
    [
        ["pair"],
        ["pair", "wat"],
        ["pair", "approve"],
        ["pair", "approve", "discord", "42"],
        ["pair", "approve-code"],
        ["pair", "revoke", "telegram"],
    ],
)
def test_cli_usage_errors_exit_2_and_change_nothing(
    manager: PairingManager, argv: list[str]
) -> None:
    assert pair_cli.main(argv, manager) == 2
    assert manager.load().approved == {}
