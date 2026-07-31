"""The tool and its ACI boundary (ch04 research-loop).

Teaching point: the *Agent-Computer Interface* is a contract, not a suggestion.
``WEB_SEARCH_TOOL`` is the JSON schema the model sees; ``WebSearchInput`` is
what actually gates execution. Every ``tool_use`` block the model emits is
validated against the pydantic model BEFORE :func:`web_search` runs, so
malformed model output can never reach real code.

The TypeScript original uses zod for exactly this; pydantic plays the same
role here — same boundary, same "reject before executing" behaviour.
"""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import quote

from pydantic import BaseModel, Field

# Simulated network latency, so the example feels like a real tool call.
SEARCH_LATENCY_SECONDS = 0.12


class WebSearchInput(BaseModel):
    """ACI boundary: enforces shape before any execution."""

    query: str = Field(min_length=3)


# Anthropic tool definition consumed by the messages.create call.
WEB_SEARCH_TOOL: dict[str, Any] = {
    "name": "web_search",
    "description": (
        "Search the web for a short factual answer. Use a specific, focused query."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query (3+ characters).",
            },
        },
        "required": ["query"],
    },
}


async def web_search(args: WebSearchInput) -> str:
    """Stand-in for a real search API (Tavily, Brave, Exa, ...).

    Replace this function body to wire in a real provider — nothing else in
    the loop has to change.
    """
    await asyncio.sleep(SEARCH_LATENCY_SECONDS)
    return (
        f'[web_search result for "{args.query}"]\n'
        f"Source: https://example.com/search?q={quote(args.query, safe='')}\n"
        "Summary: This is a synthetic result. In a real deployment, replace "
        "web_search() with a call to Tavily, Brave Search, or Exa and return "
        "the snippet + URL here. The agent will cite whatever you return."
    )
