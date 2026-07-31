"""The CLI shell. Thin by design, so there is little to test: that it wires the
three workers into the dispatch table, and that a run prints a transcript and
exits 0 with no key set.
"""

from __future__ import annotations

import pytest
from llm import OfflineLlm
from main import DEFAULT_MESSAGE, build_workers, main
from workers import WorkerRequest


def test_the_dispatch_table_covers_every_domain() -> None:
    workers = build_workers(OfflineLlm())
    assert sorted(workers) == ["billing", "technical", "triage"]
    for domain, worker in workers.items():
        assert worker.domain == domain


def test_workers_take_the_fixture_they_are_given() -> None:
    workers = build_workers(OfflineLlm(), {})
    reply = workers["billing"].handle(WorkerRequest("CLT-001", "refund please"))
    assert "couldn't find any orders" in reply.text


def test_cli_runs_keyless_and_exits_zero(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    exit_code = main(["My laptop screen is cracked"])
    out = capsys.readouterr().out

    assert exit_code == 0
    assert "mode: offline (keyword router)" in out
    assert "Customer (CLT-001): My laptop screen is cracked" in out
    assert "[Supervisor] route: technical" in out
    assert "[Technical Specialist]" in out


def test_cli_accepts_a_client_id_and_defaults_the_message(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr("sys.stdin", None)  # no terminal, no pipe
    assert main(["--client-id", "CLT-002"]) == 0
    out = capsys.readouterr().out

    assert f"Customer (CLT-002): {DEFAULT_MESSAGE}" in out
    assert "not eligible for a refund" in out  # CLT-002's last order was returned
