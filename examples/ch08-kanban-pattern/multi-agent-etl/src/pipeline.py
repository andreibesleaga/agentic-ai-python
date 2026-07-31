"""The ETL pipeline itself: four agents, four tasks, one board.

This is the direct translation of the TypeScript original's `src/index.ts` -
same agent names, same roles/goals/backgrounds, same task titles and prompts,
same `{taskResult:taskN}` wiring, same `external_validation_required` gate on the
last task. Only the tools differ (local fixtures instead of HTTP fetchers) and
the framework underneath is `kanban.py` instead of KaibanJS.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from kanban import Agent, Task, TaskStatus, Team, WorkflowStatus
from llm import Llm
from tools import invoice_tool, pricing_tool

TEAM_NAME = "Enterprise Document Processing Pipeline"


def build_team(
    llm: Llm,
    samples_dir: Path,
    extraction_model: str,
    reasoning_model: str,
) -> Team:
    """Assemble the board. Every collaborator (the model, the fixtures directory,
    the model ids) is passed in, so tests build the exact same team offline."""
    document_extractor = Agent(
        name="Extraction Alpha",
        role="Senior Document Parsing Specialist",
        goal=(
            "Accurately extract vendor entities, line items, and total costs from "
            "unstructured PDF invoices."
        ),
        background=(
            "Expert in semantic search, financial document analysis, and handling "
            "unstructured data."
        ),
        model=extraction_model,
        llm=llm,
        tools=[invoice_tool(samples_dir)],
    )
    spreadsheet_analyzer = Agent(
        name="Extraction Beta",
        role="Tabular Data Analyst",
        goal=(
            "Extract and analyze historical vendor pricing and procurement records "
            "from XLS/CSV endpoints."
        ),
        background=(
            "Specialist in reading tabular data, identifying discrepancies, and "
            "processing spreadsheets."
        ),
        model=extraction_model,
        llm=llm,
        tools=[pricing_tool(samples_dir)],
    )
    data_transformer = Agent(
        name="Transform Delta",
        role="Data Normalization Engineer",
        goal=(
            "Cleanse raw extracted data from multiple sources and format it strictly "
            "into a predefined JSON schema."
        ),
        background=(
            "Specialist in data integrity, ISO date formatting, currency "
            "normalization, and JSON serialization."
        ),
        model=reasoning_model,
        llm=llm,
    )
    compliance_auditor = Agent(
        name="QA Gamma",
        role="Financial Compliance Auditor",
        goal=(
            "Review transformed JSON data for anomalies, ensure totals match, and "
            "prepare for database insertion."
        ),
        background=(
            "Strict enterprise auditor ensuring no malformed or fraudulent data "
            "enters the ERP system."
        ),
        model=reasoning_model,
        llm=llm,
    )

    tasks = [
        Task(
            id="task1",
            title="PDF Invoice Extraction",
            description=(
                "Access the provided invoice document using your tools. Extract the "
                "following information:\n"
                "    1. Vendor Name and Address\n"
                "    2. Invoice Date\n"
                "    3. All Line Items (Description, Quantity, Unit Price, Total)\n"
                "    4. Grand Total.\n"
                "    Ensure absolutely no financial data is missed."
            ),
            expected_output="A detailed text summary of all extracted invoice data.",
            agent=document_extractor,
        ),
        Task(
            id="task2",
            title="XLS Procurement Record Extraction",
            description=(
                "Access the tabular pricing records using your tools. Retrieve the "
                "historical pricing\n"
                "    records for the vendor identified in the invoice. Return the "
                "standard approved pricing for the items."
            ),
            expected_output="A structured list of historical approved prices for the vendor.",
            agent=spreadsheet_analyzer,
        ),
        Task(
            id="task3",
            title="Data Normalization and Reconciliation",
            description=(
                "Take the raw PDF data: {taskResult:task1} and the XLS pricing data: "
                "{taskResult:task2}.\n"
                "    1. Reconcile the data to ensure the invoice prices match the "
                "historical XLS prices.\n"
                "    2. Cleanse the data (remove currency symbols, format dates to "
                "ISO 8601).\n"
                "    3. Structure the final reconciled data EXACTLY as a valid JSON object."
            ),
            expected_output=(
                "A perfectly formatted, validated JSON string representing the "
                "reconciled invoice."
            ),
            agent=data_transformer,
        ),
        Task(
            id="task4",
            title="Compliance Review and ERP Load Preparation",
            description=(
                "Review the final JSON output: {taskResult:task3}. Verify that the "
                "Grand Total matches\n"
                "    the mathematical sum of the line items. If it passes, output the "
                "final approved JSON payload."
            ),
            expected_output="The final, audited JSON payload ready for ERP loading.",
            agent=compliance_auditor,
            external_validation_required=True,  # Triggers the HITL Kanban Pause
        ),
    ]

    return Team(
        name=TEAM_NAME,
        agents=[
            document_extractor,
            spreadsheet_analyzer,
            data_transformer,
            compliance_auditor,
        ],
        tasks=tasks,
    )


def attach_auto_approval(team: Team, log: Callable[[str], None]) -> None:
    """The Human-in-the-Loop gate, wired exactly as the TypeScript original wires it.

    The TS script auto-approves from a 3-second `setTimeout` "to demonstrate moving
    forward"; this port approves inline, inside the `BLOCKED` callback. Same board
    transitions, no wall clock - which is what keeps the end-to-end test deterministic.
    """

    def on_workflow_status_change(status: WorkflowStatus) -> None:
        if status is not WorkflowStatus.BLOCKED:
            return
        for task in team.get_tasks_by_status(TaskStatus.AWAITING_VALIDATION):
            log(f" Mandatory Human Intervention required for: {task.title}")
            log("Please review the payload before approving the database load.")
            log("[Auto-Approve Demo] Triggering validation approval automatically...")
            team.validate_task(task.id)

    team.on_workflow_status_change(on_workflow_status_change)
