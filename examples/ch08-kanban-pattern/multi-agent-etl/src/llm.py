"""The LLM seam (ch08 multi-agent-etl) - the ONE interface between the Kanban
board and a model, plus the deterministic stand-in that lets the whole pipeline
run with no API key and no network.

Two implementations sit behind :class:`Llm`:
  - :class:`OpenAiLlm` - real `openai` SDK calls, on the same model ids the
    TypeScript original configures (`gpt-4o-mini` for the extractors, `gpt-4o`
    for the transformer and the auditor).
  - :class:`FixtureLlm` - the offline fake. It does not pretend to be a model: it
    *parses the fixtures out of the very prompt a real model would have read* and
    emits the shape that task expects. That is what makes the reconciliation
    assertion (grand total == sum of the line items) deterministic.

:func:`make_llm` implements the repo-wide offline-fallback invariant:
key absent -> the fake; key present -> real calls; key present but the call
raises -> the same fake output, never a crash and never a leaked provider error.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

# Model ids copied from the TypeScript original's `llmConfig` blocks.
DEFAULT_EXTRACTION_MODEL = "gpt-4o-mini"  # Extraction Alpha, Extraction Beta
DEFAULT_REASONING_MODEL = "gpt-4o"  # Transform Delta, QA Gamma

MAX_OUTPUT_TOKENS = 1500


@dataclass(frozen=True)
class LlmRequest:
    """One completion request. `task_id` is the board's task id, carried along so the
    offline fake can key its scripted answer on *which* task is asking - the same role
    call order plays in ch03's scripted mock."""

    system: str
    user: str
    model: str
    task_id: str


class Llm(Protocol):
    def complete(self, req: LlmRequest) -> str: ...

    @property
    def live(self) -> bool:
        """True = talking to a real provider; False = the deterministic fake."""
        ...


class OpenAiLlm:
    """Live calls through the `openai` SDK. Wraps every call so a provider outage,
    a rate limit or a bad key degrades to the deterministic fake instead of taking
    the pipeline down. `client` is injectable so that fallback branch is testable
    without a network."""

    live = True

    def __init__(self, api_key: str, fallback: Llm, client: Any | None = None) -> None:
        if client is None:
            from openai import OpenAI

            client = OpenAI(api_key=api_key)
        self._client = client
        self._fallback = fallback

    def complete(self, req: LlmRequest) -> str:
        try:
            response = self._client.chat.completions.create(
                model=req.model,
                max_tokens=MAX_OUTPUT_TOKENS,
                messages=[
                    {"role": "system", "content": req.system},
                    {"role": "user", "content": req.user},
                ],
            )
            return response.choices[0].message.content or ""
        except Exception:
            # The offline-fallback invariant: a live failure produces exactly the
            # output we would have produced with no key at all.
            return self._fallback.complete(req)


class FixtureLlm:
    """The offline fake: a lookup from task id to a small deterministic parser.

    A task id it does not know answers with an empty string - which is precisely the
    "no payload" condition the CLI exits non-zero on, so that failure path is
    reachable without inventing a special test double.
    """

    live = False

    def complete(self, req: LlmRequest) -> str:
        responder = _RESPONDERS.get(req.task_id)
        if responder is None:
            return ""
        return responder(req.user)


def make_llm(fallback: Llm, api_key: str | None) -> Llm:
    """Real provider when a key is configured, the deterministic fake otherwise.
    This one function is what lets identical pipeline code run live or fully offline."""
    if not api_key:
        return fallback
    return OpenAiLlm(api_key=api_key, fallback=fallback)


# ---------------------------------------------------------------------------
# The deterministic fixture parsers - one per task on the board.
# ---------------------------------------------------------------------------

# `- Super Widget (Qty: 10, Unit Price: $50.00, Total: $500.00)` in samples/invoice.txt
_RAW_ITEM_RE = re.compile(
    r"^-\s*(?P<description>[^(]+?)\s*\(Qty:\s*(?P<quantity>\d+),\s*"
    r"Unit Price:\s*\$(?P<unit_price>\d+\.\d{2}),\s*Total:\s*\$(?P<total>\d+\.\d{2})\)",
    re.MULTILINE,
)

# `Acme Corp,Super Widget,50.00` in samples/historical_pricing.csv (the header row,
# having no numeric third column, does not match).
_CSV_ROW_RE = re.compile(
    r"^(?P<vendor>[^,\n]+),(?P<item>[^,\n]+),(?P<price>\d+\.\d{2})\s*$",
    re.MULTILINE,
)

# The labelled line shapes tasks 1 and 2 emit and task 3 reads back. Money is matched
# as an exact `1234.56` shape so a sentence continuing after an interpolated result
# (`...approved_unit_price: 20.00.\n`) cannot be swallowed into the number.
_SUMMARY_ITEM_RE = re.compile(
    r"^-\s*item:\s*(?P<description>[^|]+?)\s*\|\s*qty:\s*(?P<quantity>\d+)\s*\|\s*"
    r"unit_price:\s*\$(?P<unit_price>\d+\.\d{2})\s*\|\s*total:\s*\$(?P<total>\d+\.\d{2})",
    re.MULTILINE,
)
_PRICING_ROW_RE = re.compile(
    r"^-\s*vendor:\s*(?P<vendor>[^|]+?)\s*\|\s*item:\s*(?P<item>[^|]+?)\s*\|\s*"
    r"approved_unit_price:\s*(?P<price>\d+\.\d{2})",
    re.MULTILINE,
)

CENT = 0.01


def _labelled_field(text: str, label: str) -> str:
    """Read a `Label: value` field out of a prompt, up to the end of its line.

    Not anchored to the start of a line: an interpolated `{taskResult:taskN}` lands
    mid-sentence, so the first field of a quoted result is never at column 0. The
    `\\b` and the colon keep `Vendor:` from matching `Vendor Name:`.
    """
    match = re.search(rf"\b{label}:\s*(.+)$", text, re.MULTILINE)
    return match.group(1).strip() if match else ""


def _money(text: str) -> float:
    """`$1500.00` -> `1500.0`. Currency-symbol stripping is one of the three jobs the
    TypeScript transformation task asks its agent to do."""
    return float(text.replace("$", "").replace(",", "").strip() or 0)


def _extract_invoice(prompt: str) -> str:
    """Task 1 - Extraction Alpha reads samples/invoice.txt out of its tool block and
    writes the text summary the task's `expected_output` asks for."""
    lines = [
        f"Vendor: {_labelled_field(prompt, 'Vendor Name')}",
        f"Address: {_labelled_field(prompt, 'Address')}",
        f"Invoice Date: {_labelled_field(prompt, 'Invoice Date')}",
        f"Grand Total: {_labelled_field(prompt, 'Grand Total')}",
        "Line Items:",
    ]
    for item in _RAW_ITEM_RE.finditer(prompt):
        lines.append(
            f"- item: {item['description']} | qty: {item['quantity']}"
            f" | unit_price: ${item['unit_price']} | total: ${item['total']}"
        )
    return "\n".join(lines)


def _extract_pricing(prompt: str) -> str:
    """Task 2 - Extraction Beta reads samples/historical_pricing.csv and lists the
    approved unit prices. It has no view of task 1, so it returns every vendor's rows
    and lets the transformation task match on item name."""
    lines = ["Approved pricing records:"]
    for row in _CSV_ROW_RE.finditer(prompt):
        lines.append(
            f"- vendor: {row['vendor']} | item: {row['item']}"
            f" | approved_unit_price: {row['price']}"
        )
    return "\n".join(lines)


def _transform(prompt: str) -> str:
    """Task 3 - Transform Delta reconciles the two extractions into one JSON object:
    currency symbols stripped, every line item annotated with the historically
    approved unit price and whether it matches."""
    approved = {row["item"]: float(row["price"]) for row in _PRICING_ROW_RE.finditer(prompt)}
    line_items = []
    for item in _SUMMARY_ITEM_RE.finditer(prompt):
        description = item["description"]
        unit_price = _money(item["unit_price"])
        line_items.append(
            {
                "description": description,
                "quantity": int(item["quantity"]),
                "unit_price": unit_price,
                "total": _money(item["total"]),
                "approved_unit_price": approved.get(description),
                "price_matches_history": approved.get(description) == unit_price,
            }
        )
    payload = {
        "vendor": _labelled_field(prompt, "Vendor"),
        "address": _labelled_field(prompt, "Address"),
        "invoice_date": _labelled_field(prompt, "Invoice Date"),
        "currency": "USD",
        "line_items": line_items,
        "grand_total": _money(_labelled_field(prompt, "Grand Total")),
    }
    return json.dumps(payload, indent=2)


def _audit(prompt: str) -> str:
    """Task 4 - QA Gamma re-does the arithmetic. The TypeScript prompt says "If it
    passes, output the final approved JSON payload", so a mismatch deliberately
    produces NO payload - which the CLI turns into a non-zero exit."""
    payload = _first_json_object(prompt)
    if payload is None:
        return ""
    line_item_sum = round(sum(item["total"] for item in payload["line_items"]), 2)
    if abs(line_item_sum - payload["grand_total"]) >= CENT:
        return ""
    payload["audit"] = {
        "status": "APPROVED",
        "line_item_sum": line_item_sum,
        "grand_total_matches": True,
    }
    return json.dumps(payload, indent=2)


def _first_json_object(text: str) -> dict | None:
    """Pull the first JSON object out of a prompt, tolerating the prose around it."""
    start = text.find("{")
    if start < 0:
        return None
    try:
        value, _ = json.JSONDecoder().raw_decode(text[start:])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


_RESPONDERS: dict[str, Callable[[str], str]] = {
    "task1": _extract_invoice,
    "task2": _extract_pricing,
    "task3": _transform,
    "task4": _audit,
}
