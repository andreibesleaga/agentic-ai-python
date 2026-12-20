"""The ch13 §13.10 orchestrator — the load-bearing component.

One coroutine, `run(msg, deps)`, implementing the §13.10.4 state machine:

    pairing.check
       |- not approved -> pairing_required   (no LLM call, no filesystem read)
       `- approved     -> llm.call
                            |- end_turn -> result (ok)
                            `- tool_use -> tool.read_text_file -> llm.call (loop)
                                `- budget exceeded at any tick -> budget_exceeded

Every transition is wrapped in a telemetry span, so Chapter 14's swap to a real
OpenTelemetry SDK is a one-module change. Port of `src/orchestrator.ts`: same
system prompt, same tool schema, same `max_tokens`, same failure reasons.

The orchestrator itself reads no environment variable, opens no file and knows
no clock — every collaborator arrives in `deps`.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from functools import partial

from agent_types import AgentFailure, AgentOk, AgentResult, ChannelMessage
from budget import Budget, BudgetOptions, BudgetReason
from fs_client import FileReader
from llm import (
    ContentBlock,
    ImageBlock,
    ImageSource,
    Llm,
    LlmCallArgs,
    LlmMessage,
    LlmTool,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    default_model,
)
from pairing import PairingManager
from telemetry import Telemetry

MAX_TOKENS = 1024

LLM_ERROR_DETAIL = "the model call failed"

log = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a helpful local personal assistant. The user grants you read-only "
    "access to a single sandboxed directory through the `read_text_file` tool. "
    "Refuse to discuss anything outside that directory. Quote file contents "
    "verbatim when the user asks for them, and cite the file path you read."
)

READ_TEXT_FILE_TOOL = LlmTool(
    name="read_text_file",
    description=(
        "Read a UTF-8 text file inside the agent's allowed directory. Paths "
        "outside the allowed directory will be rejected by the sandbox."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": (
                    "Path relative to the allowed directory "
                    "(e.g. 'notes.md' or 'subdir/file.txt')."
                ),
            },
        },
        "required": ["path"],
    },
)

#: How the operator is told to approve a sender, quoted back on the channel.
PAIR_CLI = "uv run python examples/ch13-advanced-agentic/personal-agent/src/pair_cli.py"

BUDGET_DETAILS: dict[BudgetReason, str] = {
    "tokens": "token budget exhausted",
    "iterations": "iteration budget exhausted",
    "wallclock": "wall-clock budget exhausted",
}


@dataclass
class OrchestratorDeps:
    """Everything `run` needs from the outside world, built at the edge."""

    llm: Llm
    files: FileReader
    pairing: PairingManager
    telemetry: Telemetry
    budget_options: BudgetOptions | None = None
    model: str | None = None


def build_initial_messages(msg: ChannelMessage) -> list[LlmMessage]:
    """The first user turn: text, plus a base64 image block when one arrived."""
    content: list[ContentBlock] = [TextBlock(text=msg.text)]
    if msg.image_base64 and msg.image_mime:
        content.append(
            ImageBlock(source=ImageSource(media_type=msg.image_mime, data=msg.image_base64))
        )
    return [LlmMessage(role="user", content=content)]


def extract_text(content: list[ContentBlock]) -> str:
    return "\n".join(b.text for b in content if isinstance(b, TextBlock)).strip()


async def _pairing_gate(msg: ChannelMessage, deps: OrchestratorDeps) -> AgentFailure | None:
    """§13.10.1 (a): no model tokens are spent on an unapproved sender."""
    attrs = {"channel": msg.channel, "fromId": msg.from_id}
    approved = await deps.telemetry.span(
        "pairing.check", attrs, lambda: deps.pairing.is_approved(msg.channel, msg.from_id)
    )
    if approved:
        return None

    code = await deps.telemetry.span(
        "pairing.request", attrs, lambda: deps.pairing.request_pairing(msg.channel, msg.from_id)
    )
    return AgentFailure(
        reason="pairing_required",
        detail=(
            f"Pairing required. Run: {PAIR_CLI} approve {msg.channel} {msg.from_id}"
            f"  (or:  {PAIR_CLI} approve-code {code})"
        ),
        trace=deps.telemetry.trace(),
    )


async def _dispatch_tool_use(tool_use: ToolUseBlock, deps: OrchestratorDeps) -> ToolResultBlock:
    """§13.10.1 (b): every tool_use gets a tool_result, success or not.

    A sandbox refusal comes back as `is_error=True` text the model can read and
    apologise for — it never propagates as an exception, and it never carries
    file bytes the sandbox declined to hand over.
    """
    if tool_use.name != "read_text_file":
        return ToolResultBlock(
            tool_use_id=tool_use.id,
            content=f"Unknown tool: {tool_use.name}",
            is_error=True,
        )

    path = tool_use.input.get("path")
    path_arg = path if isinstance(path, str) else ""
    try:
        text = await deps.telemetry.span(
            "tool.read_text_file",
            {"path": path_arg},
            partial(deps.files.read_text_file, path_arg),
        )
    except Exception as exc:  # noqa: BLE001 - a refused read is data, not a crash
        return ToolResultBlock(
            tool_use_id=tool_use.id,
            content=f"Sandbox rejected read: {exc}",
            is_error=True,
        )
    return ToolResultBlock(tool_use_id=tool_use.id, content=text)


def _budget_stop(budget: Budget, deps: OrchestratorDeps) -> AgentFailure | None:
    """§13.10.1 (e): count this trip round the loop, then check every cap."""
    budget.tick()
    exceeded = budget.exceeded()
    if exceeded is None:
        return None
    return AgentFailure(
        reason="budget_exceeded",
        detail=BUDGET_DETAILS[exceeded],
        trace=deps.telemetry.trace(),
    )


async def _final_answer(content: list[ContentBlock], deps: OrchestratorDeps) -> AgentOk:
    """No tool calls in the model's turn means it answered. Close the trace."""
    text = extract_text(content)
    await deps.telemetry.span("result", {"ok": True, "length": len(text)}, lambda: None)
    return AgentOk(output=text, trace=deps.telemetry.trace())


async def run(msg: ChannelMessage, deps: OrchestratorDeps) -> AgentResult:
    """Run one inbound message to a final answer or a typed failure."""
    model = deps.model or default_model()
    budget = Budget(deps.budget_options)

    refused = await _pairing_gate(msg, deps)
    if refused is not None:
        return refused

    messages = build_initial_messages(msg)

    while True:
        halted = _budget_stop(budget, deps)
        if halted is not None:
            return halted

        args = LlmCallArgs(
            model=model,
            system=SYSTEM_PROMPT,
            messages=messages,
            tools=[READ_TEXT_FILE_TOOL],
            max_tokens=MAX_TOKENS,
        )
        attrs = {"model": model, "iteration": budget.snapshot().iterations_used}
        try:
            response = await deps.telemetry.span("llm.call", attrs, partial(deps.llm.call, args))
        except Exception:  # noqa: BLE001 - a provider failure is a typed result
            # The provider's text may carry request details: keep it in the local log only.
            log.exception("model call failed")
            return AgentFailure(
                reason="llm_error", detail=LLM_ERROR_DETAIL, trace=deps.telemetry.trace()
            )

        budget.charge(response.usage)
        messages.append(LlmMessage(role="assistant", content=response.content))

        tool_uses = [b for b in response.content if isinstance(b, ToolUseBlock)]
        if not tool_uses:
            return await _final_answer(response.content, deps)

        results = await asyncio.gather(*(_dispatch_tool_use(tu, deps) for tu in tool_uses))
        messages.append(LlmMessage(role="user", content=list(results)))
