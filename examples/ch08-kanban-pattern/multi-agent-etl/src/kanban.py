"""A minimal Kanban orchestration framework - the teaching point of Chapter 8.

The TypeScript original runs on KaibanJS. Python has no equivalent library, so
this module *is* the framework: five task states, four workflow states, and one
`Team.start()` state machine you can read top to bottom. Everything KaibanJS does
that the chapter's prose describes is here and nothing else:

  - a board of `Task` cards that move `TODO -> DOING -> DONE`;
  - `{taskResult:taskN}` interpolation, so a task's description can quote the
    output of an earlier task (KaibanJS' result-passing syntax, kept verbatim);
  - `external_validation_required`, which parks a card in `AWAITING_VALIDATION`
    and puts the whole workflow in `BLOCKED` until a human calls `validate_task`;
  - an `on_workflow_status_change` hook and an ASCII `render_board()` renderer
    standing in for KaibanJS' visual board.

This module is the pure core: no I/O, no network, no environment, no clock. The
model (`Llm`) and the data sources (`Tool`) are collaborators passed in from the
edges, which is exactly what makes the whole pipeline runnable offline.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum

from llm import Llm, LlmRequest


class TaskStatus(StrEnum):
    """The five columns of the board. Names are KaibanJS' names on purpose - the
    chapter's prose refers to them, and `get_tasks_by_status('AWAITING_VALIDATION')`
    reads identically in both languages."""

    TODO = "TODO"
    DOING = "DOING"
    AWAITING_VALIDATION = "AWAITING_VALIDATION"
    VALIDATED = "VALIDATED"
    DONE = "DONE"


class WorkflowStatus(StrEnum):
    """The state of the board as a whole. `BLOCKED` is the interesting one: it is
    what a Human-in-the-Loop gate looks like from the orchestrator's point of view."""

    RUNNING = "RUNNING"
    BLOCKED = "BLOCKED"
    FINISHED = "FINISHED"
    ERRORED = "ERRORED"


@dataclass(frozen=True)
class Tool:
    """A tool is a name plus a zero-argument function returning text. The TypeScript
    original uses KaibanJS' `PdfSearch` and `Firecrawl`, which fetch over HTTP; this
    port reads two local fixtures instead (see `tools.py`)."""

    name: str
    fetch: Callable[[], str]


@dataclass
class Task:
    """One card on the board. `description` may contain `{taskResult:taskN}`
    placeholders, resolved against earlier tasks' results just before the agent runs."""

    id: str
    title: str
    description: str
    expected_output: str
    agent: Agent
    external_validation_required: bool = False
    status: TaskStatus = TaskStatus.TODO
    result: str = ""


@dataclass
class Agent:
    """A named specialist. `work()` is the only place the framework talks to a model:
    it renders one prompt from the agent's persona, the resolved task description and
    the output of the agent's tools, then returns the model's text."""

    name: str
    role: str
    goal: str
    background: str
    model: str
    llm: Llm
    tools: list[Tool] = field(default_factory=list)

    def work(self, task: Task, context: str) -> str:
        system = (
            f"You are {self.name}, a {self.role}.\n"
            f"Goal: {self.goal}\n"
            f"Background: {self.background}"
        )
        sections = [f"Task: {task.title}", context, f"Expected output: {task.expected_output}"]
        for tool in self.tools:
            sections.append(f"[{tool.name}]\n{tool.fetch()}")
        request = LlmRequest(
            system=system,
            user="\n\n".join(sections),
            model=self.model,
            task_id=task.id,
        )
        return self.llm.complete(request)


@dataclass(frozen=True)
class WorkflowResult:
    """What `Team.start()` hands back. `result` is the final payload and comes from
    the LAST task on the board - KaibanJS' `output.result`."""

    status: WorkflowStatus
    result: str
    error: str | None = None


TASK_RESULT_PATTERN = re.compile(r"\{taskResult:([A-Za-z0-9_]+)\}")


def interpolate_task_results(description: str, results: dict[str, str]) -> str:
    """Resolve KaibanJS' `{taskResult:taskN}` placeholders against finished tasks.

    An id with no result yet is left untouched rather than blanked, so a broken
    wiring shows up in the prompt (and in the trace) instead of silently vanishing.
    """
    return TASK_RESULT_PATTERN.sub(lambda m: results.get(m.group(1), m.group(0)), description)


CARD_WIDTH = 19  # exactly fits the longest column name, "AWAITING_VALIDATION"


def _cell(text: str) -> str:
    """Pad or truncate one card to the fixed column width."""
    if len(text) <= CARD_WIDTH:
        return text.ljust(CARD_WIDTH)
    return text[: CARD_WIDTH - 3] + "..."


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


class Team:
    """The board and its state machine.

    Usage mirrors the TypeScript original: build the agents and tasks, hand them to
    a `Team`, register an `on_workflow_status_change` listener, call `start()`.
    """

    def __init__(self, name: str, agents: list[Agent], tasks: list[Task]) -> None:
        self.name = name
        self.agents = agents
        self.tasks = tasks
        self.workflow_status = WorkflowStatus.RUNNING
        self._listeners: list[Callable[[WorkflowStatus], None]] = []
        self._error: str | None = None

    # -- public API -------------------------------------------------------

    def on_workflow_status_change(self, listener: Callable[[WorkflowStatus], None]) -> None:
        """Register a workflow-status observer. This is the HITL hook: the listener
        fires *inside* `start()` when the board goes `BLOCKED`, so it can inspect the
        pending card and call `validate_task()` before `start()` continues."""
        self._listeners.append(listener)

    def get_tasks_by_status(self, status: TaskStatus) -> list[Task]:
        """All cards currently in one column. A plain string works too, because
        `TaskStatus` is a `StrEnum` - `get_tasks_by_status('AWAITING_VALIDATION')`
        behaves exactly like the TypeScript call."""
        return [task for task in self.tasks if task.status == status]

    def validate_task(self, task_id: str) -> None:
        """The human's approval. Moves a parked card `AWAITING_VALIDATION -> VALIDATED`;
        `start()` then promotes it to `DONE` and the board resumes."""
        for task in self.tasks:
            if task.id != task_id:
                continue
            if task.status is not TaskStatus.AWAITING_VALIDATION:
                raise ValueError(f"task {task_id!r} is {task.status}, not AWAITING_VALIDATION")
            task.status = TaskStatus.VALIDATED
            return
        raise ValueError(f"no task with id {task_id!r} on this board")

    def start(self) -> WorkflowResult:
        """Run the board left to right, one card at a time.

        Returns when every card is `DONE` (`FINISHED`), when a card is waiting on a
        human (`BLOCKED`), or when an agent raised (`ERRORED`). Calling `start()`
        again resumes a `BLOCKED` board - finished cards are skipped.
        """
        self._set_workflow_status(WorkflowStatus.RUNNING)
        for task in self.tasks:
            stopped = self._advance(task)
            if stopped is not None:
                return stopped
        self._set_workflow_status(WorkflowStatus.FINISHED)
        return self._result()

    def render_board(self) -> str:
        """The ASCII stand-in for KaibanJS' visual board: five fixed columns, one
        card per task, deterministic top to bottom."""
        columns = {status: self.get_tasks_by_status(status) for status in TaskStatus}
        height = max(len(tasks) for tasks in columns.values())
        rule = "+" + "+".join("-" * (CARD_WIDTH + 2) for _ in TaskStatus) + "+"

        lines = [
            f"{self.name} [{self.workflow_status}]",
            rule,
            _row([_cell(str(status)) for status in TaskStatus]),
            rule,
        ]
        for index in range(height):
            lines.append(_row([_cell(_title_at(columns[status], index)) for status in TaskStatus]))
        lines.append(rule)
        return "\n".join(lines)

    # -- the state machine ------------------------------------------------

    def _advance(self, task: Task) -> WorkflowResult | None:
        """Move one card as far right as it can go this pass. Returns a terminal
        result if the board cannot get past this card, otherwise `None`."""
        if task.status is TaskStatus.TODO:
            failure = self._execute(task)
            if failure is not None:
                return failure
        if task.status is TaskStatus.AWAITING_VALIDATION:
            # The HITL gate. Listeners run here and may call validate_task().
            self._set_workflow_status(WorkflowStatus.BLOCKED)
        if task.status is TaskStatus.VALIDATED:
            task.status = TaskStatus.DONE
            self._set_workflow_status(WorkflowStatus.RUNNING)
        if task.status is not TaskStatus.DONE:
            return self._result()  # still parked: the board stays BLOCKED
        return None

    def _execute(self, task: Task) -> WorkflowResult | None:
        """TODO -> DOING -> (AWAITING_VALIDATION | DONE). Returns an ERRORED result
        if the agent raised - any agent or provider failure stops the board rather
        than leaving a half-written payload behind."""
        task.status = TaskStatus.DOING
        context = interpolate_task_results(task.description, self._results())
        try:
            task.result = task.agent.work(task, context)
        except Exception as error:
            self._error = f"{type(error).__name__}: {error}"
            self._set_workflow_status(WorkflowStatus.ERRORED)
            return self._result()
        task.status = (
            TaskStatus.AWAITING_VALIDATION
            if task.external_validation_required
            else TaskStatus.DONE
        )
        return None

    def _results(self) -> dict[str, str]:
        return {task.id: task.result for task in self.tasks if task.status is TaskStatus.DONE}

    def _set_workflow_status(self, status: WorkflowStatus) -> None:
        self.workflow_status = status
        for listener in self._listeners:
            listener(status)

    def _result(self) -> WorkflowResult:
        payload = self.tasks[-1].result if self.tasks else ""
        return WorkflowResult(status=self.workflow_status, result=payload, error=self._error)


def _title_at(tasks: list[Task], index: int) -> str:
    return tasks[index].title if index < len(tasks) else ""
