"""Unit tests for src/tools.py — port of tests/tools.test.ts.

No API key required — web_search() is a local stub.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from pydantic import ValidationError
from tools import WEB_SEARCH_TOOL, WebSearchInput, web_search


def parses(data: Any) -> bool:
    """The pydantic twin of zod's `safeParse(...).success`."""
    try:
        WebSearchInput.model_validate(data)
    except ValidationError:
        return False
    return True


# ── WebSearchInput (pydantic schema / ACI boundary) ───────────────────────────


def test_accepts_a_valid_query_of_three_or_more_characters() -> None:
    assert parses({"query": "EU AI Act"})


def test_accepts_the_minimum_length_query() -> None:
    assert parses({"query": "abc"})


def test_rejects_a_query_shorter_than_three_characters() -> None:
    assert not parses({"query": "ab"})


def test_rejects_an_empty_string_query() -> None:
    assert not parses({"query": ""})


def test_rejects_a_missing_query_field() -> None:
    assert not parses({})


def test_rejects_a_non_string_query() -> None:
    assert not parses({"query": 42})
    assert not parses({"query": None})


def test_strips_extra_fields() -> None:
    # pydantic ignores unknown keys by default, exactly as zod does.
    parsed = WebSearchInput.model_validate({"query": "hello", "extra": True})
    assert parsed.query == "hello"
    assert "extra" not in parsed.model_dump()


# ── WEB_SEARCH_TOOL (tool definition shape) ───────────────────────────────────


def test_tool_has_the_required_name_field() -> None:
    assert WEB_SEARCH_TOOL["name"] == "web_search"


def test_tool_has_a_non_empty_description() -> None:
    assert isinstance(WEB_SEARCH_TOOL["description"], str)
    assert len(WEB_SEARCH_TOOL["description"]) > 0


def test_tool_input_schema_type_is_object() -> None:
    assert WEB_SEARCH_TOOL["input_schema"]["type"] == "object"


def test_tool_input_schema_requires_query() -> None:
    assert "query" in WEB_SEARCH_TOOL["input_schema"]["required"]


def test_tool_input_schema_query_property_is_a_string() -> None:
    assert WEB_SEARCH_TOOL["input_schema"]["properties"]["query"]["type"] == "string"


# ── web_search() ──────────────────────────────────────────────────────────────


def test_web_search_returns_a_non_empty_string() -> None:
    result = asyncio.run(web_search(WebSearchInput(query="EU AI Act timeline")))
    assert isinstance(result, str)
    assert len(result) > 0


def test_web_search_includes_the_query_in_the_result() -> None:
    result = asyncio.run(web_search(WebSearchInput(query="ReAct prompting")))
    assert "ReAct prompting" in result


def test_web_search_includes_a_url_like_string() -> None:
    result = asyncio.run(web_search(WebSearchInput(query="actor model")))
    assert re.search(r"https?://", result)


def test_web_search_returns_distinct_results_for_distinct_queries() -> None:
    first = asyncio.run(web_search(WebSearchInput(query="query one here")))
    second = asyncio.run(web_search(WebSearchInput(query="query two here")))
    assert first != second
