"""The Kanban framework's state machine, tested directly and without any LLM.

Everything the chapter's prose claims about the board is asserted here: the five
task states, the four workflow states, `{taskResult:taskN}` interpolation, the
BLOCKED / validate / resume cycle, and the board renderer.
"""

from __future__ import annotations

import pytest
from kanban import (
    Agent,
    Task,
    TaskStatus,
    Team,
    Tool,
    WorkflowStatus,
    interpolate_task_results,
)
from llm import LlmRequest


class EchoLlm:
    """Answers with a fixed reply per call and records every request it saw."""

    live = False

    def __init__(self, replies: dict[str, str]) -> None:
        self.replies = replies
        self.seen: list[LlmRequest] = []

    def complete(self, req: LlmRequest) -> str:
        self.seen.append(req)
        return self.replies.get(req.task_id, f"result of {req.task_id}")


class ExplodingLlm:
    live = False

    def complete(self, req: LlmRequest) -> str:
        raise RuntimeError("provider is down")


def make_agent(llm: object, tools: list[Tool] | None = None) -> Agent:
    return Agent(
        name="Test Agent",
        role="Tester",
        goal="Verify component initialization",
        background="Testing suite",
        model="gpt-4o-mini",
        llm=llm,  # type: ignore[arg-type]
        tools=tools or [],
    )


def make_task(task_id: str, agent: Agent, **overrides: object) -> Task:
    defaults: dict = {
        "id": task_id,
        "title": f"Task {task_id}",
        "description": "Do the thing",
        "expected_output": "Clean test run",
        "agent": agent,
    }
    defaults.update(overrides)
    return Task(**defaults)


# --- ported from the TypeScript etl.test.ts -------------------------------


def test_agents_and_tasks_initialize_with_todo_status() -> None:
    agent = make_agent(EchoLlm({}))
    task = Task(
        id="task1",
        title="Test Task",
        description="Verify state and config",
        expected_output="Clean test run",
        agent=agent,
    )
    assert agent.name == "Test Agent"
    assert task.title == "Test Task"
    assert task.status is TaskStatus.TODO
    assert task.external_validation_required is False


# --- {taskResult:taskN} interpolation -------------------------------------


def test_interpolation_replaces_known_task_ids() -> None:
    text = "PDF data: {taskResult:task1} and XLS data: {taskResult:task2}."
    assert (
        interpolate_task_results(text, {"task1": "ALPHA", "task2": "BETA"})
        == "PDF data: ALPHA and XLS data: BETA."
    )


def test_interpolation_leaves_unresolved_placeholders_in_place() -> None:
    text = "Review: {taskResult:task9}"
    assert interpolate_task_results(text, {"task1": "ALPHA"}) == "Review: {taskResult:task9}"


def test_interpolation_is_a_no_op_without_placeholders() -> None:
    assert interpolate_task_results("plain text", {"task1": "ALPHA"}) == "plain text"


def test_task_description_reaches_the_agent_already_interpolated() -> None:
    llm = EchoLlm({"task1": "ALPHA"})
    agent = make_agent(llm)
    team = Team(
        name="Board",
        agents=[agent],
        tasks=[
            make_task("task1", agent),
            make_task("task2", agent, description="Use {taskResult:task1} now"),
        ],
    )
    team.start()
    assert "Use ALPHA now" in llm.seen[1].user


def test_agent_prompt_carries_persona_expected_output_and_tool_output() -> None:
    llm = EchoLlm({})
    tool = Tool(name="read_fixture", fetch=lambda: "FIXTURE BODY")
    agent = make_agent(llm, tools=[tool])
    team = Team(name="Board", agents=[agent], tasks=[make_task("task1", agent)])
    team.start()

    request = llm.seen[0]
    assert request.task_id == "task1"
    assert request.model == "gpt-4o-mini"
    assert "Test Agent" in request.system
    assert "Tester" in request.system
    assert "Expected output: Clean test run" in request.user
    assert "[read_fixture]\nFIXTURE BODY" in request.user


# --- the state machine ----------------------------------------------------


def test_a_board_without_validation_runs_straight_to_finished() -> None:
    agent = make_agent(EchoLlm({"task1": "A", "task2": "B"}))
    team = Team(
        name="Board",
        agents=[agent],
        tasks=[make_task("task1", agent), make_task("task2", agent)],
    )
    result = team.start()

    assert result.status is WorkflowStatus.FINISHED
    assert result.error is None
    assert [task.status for task in team.tasks] == [TaskStatus.DONE, TaskStatus.DONE]
    assert result.result == "B"  # the payload is the LAST task's result


def test_external_validation_blocks_the_workflow() -> None:
    agent = make_agent(EchoLlm({"task1": "A"}))
    gated = make_task("task1", agent, external_validation_required=True)
    team = Team(name="Board", agents=[agent], tasks=[gated])

    result = team.start()

    assert result.status is WorkflowStatus.BLOCKED
    assert gated.status is TaskStatus.AWAITING_VALIDATION
    assert team.get_tasks_by_status(TaskStatus.AWAITING_VALIDATION) == [gated]
    assert team.get_tasks_by_status("AWAITING_VALIDATION") == [gated]  # StrEnum: str works too


def test_a_blocked_board_does_not_run_later_tasks() -> None:
    llm = EchoLlm({})
    agent = make_agent(llm)
    team = Team(
        name="Board",
        agents=[agent],
        tasks=[
            make_task("task1", agent, external_validation_required=True),
            make_task("task2", agent),
        ],
    )
    team.start()

    assert [req.task_id for req in llm.seen] == ["task1"]
    assert team.tasks[1].status is TaskStatus.TODO


def test_validate_task_then_restart_resumes_the_board() -> None:
    agent = make_agent(EchoLlm({"task1": "A", "task2": "FINAL"}))
    team = Team(
        name="Board",
        agents=[agent],
        tasks=[
            make_task("task1", agent, external_validation_required=True),
            make_task("task2", agent),
        ],
    )
    assert team.start().status is WorkflowStatus.BLOCKED

    team.validate_task("task1")
    assert team.tasks[0].status is TaskStatus.VALIDATED

    result = team.start()
    assert result.status is WorkflowStatus.FINISHED
    assert result.result == "FINAL"
    assert [task.status for task in team.tasks] == [TaskStatus.DONE, TaskStatus.DONE]


def test_validating_from_inside_the_blocked_callback_resumes_the_same_run() -> None:
    """This is exactly how the ETL pipeline's HITL gate works."""
    agent = make_agent(EchoLlm({"task1": "A", "task2": "FINAL"}))
    team = Team(
        name="Board",
        agents=[agent],
        tasks=[
            make_task("task1", agent, external_validation_required=True),
            make_task("task2", agent),
        ],
    )
    team.on_workflow_status_change(
        lambda status: (
            [team.validate_task(t.id) for t in team.get_tasks_by_status("AWAITING_VALIDATION")]
            if status is WorkflowStatus.BLOCKED
            else None
        )
    )

    result = team.start()  # a single start() call, no restart needed
    assert result.status is WorkflowStatus.FINISHED
    assert result.result == "FINAL"


def test_workflow_status_changes_are_announced_in_order() -> None:
    agent = make_agent(EchoLlm({}))
    team = Team(
        name="Board",
        agents=[agent],
        tasks=[make_task("task1", agent, external_validation_required=True)],
    )
    seen: list[WorkflowStatus] = []
    team.on_workflow_status_change(seen.append)
    team.on_workflow_status_change(
        lambda status: team.validate_task("task1") if status is WorkflowStatus.BLOCKED else None
    )

    team.start()
    assert seen == [
        WorkflowStatus.RUNNING,
        WorkflowStatus.BLOCKED,
        WorkflowStatus.RUNNING,
        WorkflowStatus.FINISHED,
    ]


def test_an_agent_failure_errors_the_board() -> None:
    agent = make_agent(ExplodingLlm())
    team = Team(name="Board", agents=[agent], tasks=[make_task("task1", agent)])

    result = team.start()

    assert result.status is WorkflowStatus.ERRORED
    assert result.error == "RuntimeError: provider is down"
    assert team.tasks[0].status is TaskStatus.DOING  # the card stops where it failed


def test_validate_task_rejects_an_unknown_id() -> None:
    agent = make_agent(EchoLlm({}))
    team = Team(name="Board", agents=[agent], tasks=[make_task("task1", agent)])
    with pytest.raises(ValueError, match="no task with id"):
        team.validate_task("nope")


def test_validate_task_rejects_a_task_that_is_not_awaiting_validation() -> None:
    agent = make_agent(EchoLlm({}))
    team = Team(name="Board", agents=[agent], tasks=[make_task("task1", agent)])
    with pytest.raises(ValueError, match="not AWAITING_VALIDATION"):
        team.validate_task("task1")


# --- the board renderer ---------------------------------------------------


def test_render_board_shows_every_column_and_the_workflow_status() -> None:
    agent = make_agent(EchoLlm({}))
    team = Team(
        name="My Board",
        agents=[agent],
        tasks=[make_task("task1", agent, title="Short title")],
    )
    board = team.render_board()

    assert board.splitlines()[0] == "My Board [RUNNING]"
    for status in TaskStatus:
        assert str(status) in board
    assert "Short title" in board


def test_render_board_moves_the_card_between_columns() -> None:
    agent = make_agent(EchoLlm({"task1": "A"}))
    team = Team(
        name="My Board",
        agents=[agent],
        tasks=[make_task("task1", agent, title="Only card")],
    )
    before = _column_of(team.render_board(), "Only card")
    team.start()
    after = _column_of(team.render_board(), "Only card")

    assert before == 0  # TODO
    assert after == 4  # DONE
    assert "FINISHED" in team.render_board().splitlines()[0]


def test_render_board_truncates_long_titles_to_a_fixed_width() -> None:
    agent = make_agent(EchoLlm({}))
    title = "A really quite long task title that will not fit"
    team = Team(name="B", agents=[agent], tasks=[make_task("task1", agent, title=title)])
    card_row = team.render_board().splitlines()[4]

    assert "..." in card_row
    assert title not in card_row
    # every row is the same width, which is what makes the board readable
    assert len(card_row) == len(team.render_board().splitlines()[2])


def _column_of(board: str, card_text: str) -> int:
    """Index of the board column whose cell contains `card_text`."""
    for line in board.splitlines():
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        for index, cell in enumerate(cells):
            if cell == card_text:
                return index
    raise AssertionError(f"{card_text!r} is not on the board:\n{board}")
