"""The ETL pipeline end to end, offline: the four-agent run, the reconciliation
assertion the whole example exists to make, and the non-zero-exit path.

Every test here is keyless and deterministic - the fixture-parsing fake in
`llm.py` is the only "model" involved.
"""

from __future__ import annotations

import json
from pathlib import Path

import main
import pytest
from kanban import Task, TaskStatus, Team, WorkflowResult, WorkflowStatus
from llm import (
    DEFAULT_EXTRACTION_MODEL,
    DEFAULT_REASONING_MODEL,
    FixtureLlm,
    LlmRequest,
    OpenAiLlm,
    make_llm,
)
from pipeline import attach_auto_approval, build_team
from tools import invoice_tool, pricing_tool

SAMPLES = Path(__file__).resolve().parent.parent / "samples"

CENT = 0.01


def run_pipeline(log: list[str] | None = None) -> tuple[Team, WorkflowResult]:
    """Build and run the real pipeline against the fixtures, HITL gate included."""
    sink = log if log is not None else []
    team = build_team(
        llm=FixtureLlm(),
        samples_dir=SAMPLES,
        extraction_model=DEFAULT_EXTRACTION_MODEL,
        reasoning_model=DEFAULT_REASONING_MODEL,
    )
    attach_auto_approval(team, sink.append)
    return team, team.start()


# --- the tools ------------------------------------------------------------


def test_tools_read_the_committed_fixtures() -> None:
    assert "Vendor Name: Acme Corp" in invoice_tool(SAMPLES).fetch()
    assert "Acme Corp,Super Widget,50.00" in pricing_tool(SAMPLES).fetch()


# --- the end-to-end run ---------------------------------------------------


def test_pipeline_finishes_with_every_card_done() -> None:
    team, result = run_pipeline()
    assert result.status is WorkflowStatus.FINISHED
    assert result.error is None
    assert [task.status for task in team.tasks] == [TaskStatus.DONE] * 4
    assert [agent.name for agent in team.agents] == [
        "Extraction Alpha",
        "Extraction Beta",
        "Transform Delta",
        "QA Gamma",
    ]


def test_final_payload_reconciles_grand_total_with_the_line_items() -> None:
    """The assertion the whole example builds towards: the audited payload's grand
    total equals the sum of its line items, and it came from the fixtures."""
    _, result = run_pipeline()
    payload = json.loads(result.result)

    assert payload["vendor"] == "Acme Corp"
    assert payload["invoice_date"] == "2026-03-30"
    assert payload["currency"] == "USD"
    assert len(payload["line_items"]) == 3

    line_item_sum = sum(item["total"] for item in payload["line_items"])
    assert abs(line_item_sum - payload["grand_total"]) < CENT
    assert payload["grand_total"] == 1500.0
    assert payload["audit"] == {
        "status": "APPROVED",
        "line_item_sum": 1500.0,
        "grand_total_matches": True,
    }


def test_every_invoice_price_matches_the_historical_pricing_sheet() -> None:
    _, result = run_pipeline()
    payload = json.loads(result.result)
    for item in payload["line_items"]:
        assert item["approved_unit_price"] == item["unit_price"]
        assert item["price_matches_history"] is True


def test_hitl_gate_blocks_the_load_task_and_is_auto_approved() -> None:
    log: list[str] = []
    team, result = run_pipeline(log)

    gate_notice = (
        "Mandatory Human Intervention required for: "
        "Compliance Review and ERP Load Preparation"
    )
    assert gate_notice in [line.strip() for line in log]
    assert any("Auto-Approve Demo" in line for line in log)
    assert result.status is WorkflowStatus.FINISHED
    assert team.tasks[3].external_validation_required is True


def test_the_load_task_never_runs_before_approval() -> None:
    """Without the auto-approval listener, the board parks on the HITL card."""
    team = build_team(
        llm=FixtureLlm(),
        samples_dir=SAMPLES,
        extraction_model=DEFAULT_EXTRACTION_MODEL,
        reasoning_model=DEFAULT_REASONING_MODEL,
    )
    result = team.start()

    assert result.status is WorkflowStatus.BLOCKED
    assert [task.title for task in team.get_tasks_by_status(TaskStatus.AWAITING_VALIDATION)] == [
        "Compliance Review and ERP Load Preparation"
    ]


def test_the_board_reports_the_pipeline_after_the_run() -> None:
    team, _ = run_pipeline()
    board = team.render_board()
    assert board.splitlines()[0] == "Enterprise Document Processing Pipeline [FINISHED]"
    assert board.count("PDF Invoice Extr...") == 1  # one card, truncated to the column width


# --- the empty-payload failure path ---------------------------------------


def test_exit_code_is_zero_for_a_finished_run_with_a_payload() -> None:
    _, result = run_pipeline()
    assert main.exit_code_for(result) == 0


@pytest.mark.parametrize("payload", ["", "   \n  "])
def test_exit_code_is_non_zero_on_an_empty_payload(payload: str) -> None:
    result = WorkflowResult(status=WorkflowStatus.FINISHED, result=payload)
    assert main.exit_code_for(result) == 1


def test_exit_code_is_non_zero_when_the_board_never_finished() -> None:
    blocked = WorkflowResult(status=WorkflowStatus.BLOCKED, result="{}")
    errored = WorkflowResult(status=WorkflowStatus.ERRORED, result="", error="boom")
    assert main.exit_code_for(blocked) == 1
    assert main.exit_code_for(errored) == 1


def test_a_failed_reconciliation_produces_no_payload() -> None:
    """QA Gamma is told to emit a payload only *if* the totals match. Feed it a
    tampered JSON object and it emits nothing - the empty-payload exit path."""
    tampered = json.dumps(
        {"line_items": [{"total": 500.0}, {"total": 500.0}], "grand_total": 9999.0}
    )
    answer = FixtureLlm().complete(
        LlmRequest(system="", user=f"Review: {tampered}", model="gpt-4o", task_id="task4")
    )
    assert answer == ""


def test_an_unknown_task_id_yields_an_empty_payload_and_a_non_zero_exit() -> None:
    llm = FixtureLlm()
    agent = build_team(llm, SAMPLES, "m", "m").agents[0]
    team = Team(
        name="Board",
        agents=[agent],
        tasks=[
            Task(
                id="task99",  # nothing in the fake answers to this id
                title="Unwired task",
                description="Produce the payload",
                expected_output="A payload",
                agent=agent,
            )
        ],
    )
    result = team.start()

    assert result.status is WorkflowStatus.FINISHED
    assert result.result == ""
    assert main.exit_code_for(result) == 1


# --- the LLM seam ---------------------------------------------------------


def test_make_llm_selects_the_fixture_fake_without_a_key() -> None:
    fake = FixtureLlm()
    assert make_llm(fake, None) is fake
    assert make_llm(fake, "") is fake
    assert fake.live is False


def test_make_llm_selects_openai_with_a_key() -> None:
    llm = make_llm(FixtureLlm(), "sk-test-not-a-real-key")
    assert isinstance(llm, OpenAiLlm)
    assert llm.live is True


def test_a_failing_live_call_falls_back_to_the_same_deterministic_output() -> None:
    """The offline-fallback invariant: key present, provider unreachable, no crash
    and no leaked error - the fake's answer instead. No network is touched: the
    client is injected, and its call raises."""
    live = OpenAiLlm(
        api_key="sk-test-not-a-real-key",
        fallback=FixtureLlm(),
        client=BrokenClient(),
    )

    request = LlmRequest(
        system="",
        user=invoice_tool(SAMPLES).fetch(),
        model=DEFAULT_REASONING_MODEL,
        task_id="task1",
    )
    assert live.complete(request) == FixtureLlm().complete(request)
    assert "Vendor: Acme Corp" in live.complete(request)


def test_default_model_ids_mirror_the_typescript_original() -> None:
    assert DEFAULT_EXTRACTION_MODEL == "gpt-4o-mini"
    assert DEFAULT_REASONING_MODEL == "gpt-4o"


def test_read_api_key_accepts_either_env_var_name() -> None:
    assert main.read_api_key({"OPENAI_API_KEY": "a"}) == "a"
    assert main.read_api_key({"VITE_OPENAI_API_KEY": "b"}) == "b"
    assert main.read_api_key({"VITE_OPENAI_API_KEY": "b", "OPENAI_API_KEY": "a"}) == "b"
    assert main.read_api_key({}) is None
    assert main.read_api_key({"OPENAI_API_KEY": ""}) is None


# --- the CLI --------------------------------------------------------------


def test_main_runs_the_whole_pipeline_and_exits_zero_keyless(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main.main({}) == 0
    printed = capsys.readouterr().out
    assert "(offline)" in printed
    assert "Final Database Payload:" in printed
    assert "AWAITING_VALIDATION" in printed  # the board was rendered


class BrokenCompletions:
    def create(self, **_: object) -> object:
        raise RuntimeError("503 upstream unavailable")


class BrokenChat:
    completions = BrokenCompletions()


class BrokenClient:
    """Stands in for an `openai.OpenAI` client whose every call fails."""

    chat = BrokenChat()
