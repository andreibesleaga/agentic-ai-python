"""03 - Tool Use & ACI

Scenario: "How many seconds are in 3.5 weeks?" Two tools live in a registry,
each with its own pydantic schema: `convert_units` and `calculator`. The model
emits {kind:"tool", tool, args} JSON; the Agent-Computer Interface boundary
validates the args against the tool's schema (strict mode, so a string where a
number is expected is rejected - matching the zod behaviour this mirrors). The
mock's FIRST call is deliberately invalid (`weeks` passed as the string "3.5")
- the typed error is fed back (digital common sense), the retry is valid, and
the final answer is returned. This boundary is exactly what MCP standardises
in Chapter 12.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from llm import Llm, LlmRequest, parse_json
from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from patterns.common import PatternResult, RunOpts, runtime


class ConvertArgs(BaseModel):
    model_config = ConfigDict(strict=True)
    weeks: float


class CalcArgs(BaseModel):
    model_config = ConfigDict(strict=True)
    a: float
    b: float
    op: Literal["+", "-", "*", "/"]


@dataclass
class ToolResult:
    is_error: bool
    value: str | None = None
    message: str | None = None


def _convert_units(args: ConvertArgs) -> str:
    return str(args.weeks * 7 * 24 * 60 * 60)  # weeks -> seconds


def _calculator(args: CalcArgs) -> str:
    ops = {
        "+": lambda a, b: a + b,
        "-": lambda a, b: a - b,
        "*": lambda a, b: a * b,
        "/": lambda a, b: a / b,
    }
    return str(ops[args.op](args.a, args.b))


TOOLS: dict = {
    "convert_units": (ConvertArgs, _convert_units),
    "calculator": (CalcArgs, _calculator),
}


def call_tool(name: str, args: object) -> ToolResult:
    """The ACI boundary: validate args, run safely, return typed errors. Pure."""
    entry = TOOLS.get(name)
    if entry is None:
        return ToolResult(is_error=True, message=f"unknown tool: {name}")
    schema, fn = entry
    try:
        parsed_args = schema.model_validate(args)
    except ValidationError as exc:
        msg = "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors())
        return ToolResult(is_error=True, message=f"invalid args for {name}: {msg}")
    try:
        return ToolResult(is_error=False, value=fn(parsed_args))
    except Exception as exc:  # noqa: BLE001 - surfaced as a typed tool error, not a crash
        return ToolResult(is_error=True, message=str(exc))


class ToolStep(BaseModel):
    kind: Literal["tool"]
    tool: str
    args: dict


class FinalStep(BaseModel):
    kind: Literal["final"]
    answer: str


STEP_ADAPTER: TypeAdapter = TypeAdapter(ToolStep | FinalStep)

SCRIPT: list[str] = [
    # first call -- invalid: weeks is a string
    '{"kind":"tool","tool":"convert_units","args":{"weeks":"3.5"}}',
    # retry -- valid
    '{"kind":"tool","tool":"convert_units","args":{"weeks":3.5}}',
    # final answer, grounded in the tool result
    '{"kind":"final","answer":"3.5 weeks is 2116800 seconds."}',
]

SYSTEM = (
    "Answer the question using tools. Tools: "
    "convert_units({weeks:number})->seconds, calculator({a:number,b:number,op:'+|-|*|/'}). "
    'Reply ONLY JSON: {"kind":"tool","tool":name,"args":{...}} or '
    '{"kind":"final","answer":string}. '
    "If a tool returns an error, correct the args and try again."
)


def run(llm: Llm, opts: RunOpts | None = None) -> PatternResult:
    tracer, _clock = runtime(opts)
    question = "How many seconds are in 3.5 weeks?"
    observations: list[str] = []
    max_steps = 6
    saw_error = False
    tool_calls = 0

    for step in range(max_steps):
        user = (
            f"Question: {question}\n"
            f"Observations: {' | '.join(observations) if observations else '(none)'}"
        )
        res = llm.complete(LlmRequest(system=SYSTEM, user=user, json_mode=True))
        parsed = parse_json(STEP_ADAPTER, res.text)
        if not parsed.ok:
            tracer.trace("parse.error", parsed.error)
            observations.append(f"error: {parsed.error}")
            continue

        step_value = parsed.value
        if isinstance(step_value, FinalStep):
            tracer.trace("final", step_value.answer)
            return PatternResult(
                title="03 - Tool Use & ACI",
                summary=step_value.answer,
                lines=tracer.lines,
                calls=step + 1,
                data={"answer": step_value.answer, "sawError": saw_error, "toolCalls": tool_calls},
            )

        tool_calls += 1
        tracer.trace("tool.call", {"tool": step_value.tool, "args": step_value.args})
        result = call_tool(step_value.tool, step_value.args)
        if result.is_error:
            saw_error = True
            tracer.trace("tool.error", result.message)  # fed back to the model
            observations.append(f"{step_value.tool} error: {result.message}")
        else:
            tracer.trace("tool.ok", result.value)
            observations.append(f"{step_value.tool} -> {result.value}")

    return PatternResult(
        title="03 - Tool Use & ACI",
        summary="no final answer within step budget",
        lines=tracer.lines,
        calls=max_steps,
        data={"answer": "", "sawError": saw_error, "toolCalls": tool_calls},
    )
