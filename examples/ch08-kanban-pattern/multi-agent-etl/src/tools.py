"""The two data sources, as plain tool functions.

The TypeScript original wires KaibanJS' `PdfSearch` and `Firecrawl` tools, which
fetch their inputs over HTTP - a live PDF and a live spreadsheet endpoint. This
port keeps the *shape* (an agent holds tools; a tool returns text that lands in
the prompt) and drops the transport: both tools read a fixture checked into
`samples/`. That is the whole filesystem surface of this example, and it is the
only reason `Path` appears anywhere outside `main.py`.
"""

from __future__ import annotations

from pathlib import Path

from kanban import Tool

INVOICE_FILE = "invoice.txt"  # the text content of the TS example's batch_001.pdf
PRICING_FILE = "historical_pricing.csv"  # the rows of its historical_pricing.xlsx


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def invoice_tool(samples_dir: Path) -> Tool:
    """Stands in for KaibanJS' `PdfSearch` over `batch_001.pdf`."""
    path = samples_dir / INVOICE_FILE
    return Tool(name="read_invoice_document", fetch=lambda: _read(path))


def pricing_tool(samples_dir: Path) -> Tool:
    """Stands in for KaibanJS' `Firecrawl` scrape of the pricing spreadsheet."""
    path = samples_dir / PRICING_FILE
    return Tool(name="read_historical_pricing", fetch=lambda: _read(path))
