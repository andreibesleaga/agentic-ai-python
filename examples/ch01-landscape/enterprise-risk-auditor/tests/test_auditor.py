"""Research stage - a translation of `tests/auditor.test.ts`, plus the fixture
path the TypeScript original doesn't have.

The TS suite mocks the Firecrawl and Tavily SDK modules. This port calls the two
HTTP APIs directly, so the live clients are exercised against an
`httpx.MockTransport`: no network, but the real request-building code runs and
the endpoint/params/headers are asserted. That is a stronger test than mocking
the client away, and it is still perfectly offline.
"""

from __future__ import annotations

import httpx
import pytest
from services.auditor import (
    NO_DOCS,
    FirecrawlScraper,
    TavilySearcher,
    fixture_scrape,
    fixture_search,
    gather_intelligence,
    html_to_markdown,
    make_scraper,
    make_searcher,
)


def _stub_scrape(url: str) -> str:
    return "# Security\nWe support MFA and SOC2 Type II."


def _stub_search(query: str) -> list[str]:
    return ["No recent data breaches found for this vendor."]


# --- ported from tests/auditor.test.ts --------------------------------------


def test_returns_docs_from_the_scraper_and_news_from_the_searcher() -> None:
    result = gather_intelligence("https://example.com", _stub_scrape, _stub_search)
    assert "MFA" in result.docs
    assert "No recent data breaches" in result.news


def test_appends_security_to_the_vendor_url_when_scraping() -> None:
    seen: list[str] = []

    def recording_scrape(url: str) -> str:
        seen.append(url)
        return "docs"

    gather_intelligence("https://example.com", recording_scrape, _stub_search)
    assert seen == ["https://example.com/security"]


def test_falls_back_to_no_security_docs_when_the_scrape_returns_nothing() -> None:
    result = gather_intelligence("https://example.com", lambda _url: "", _stub_search)
    assert result.docs == NO_DOCS


def test_joins_multiple_search_snippets_with_newlines() -> None:
    result = gather_intelligence("https://example.com", _stub_scrape, lambda _q: ["a", "b"])
    assert result.news == "a\nb"


def test_search_query_names_the_vendor() -> None:
    seen: list[str] = []

    def recording_search(query: str) -> list[str]:
        seen.append(query)
        return []

    gather_intelligence("https://acme.com", _stub_scrape, recording_search)
    assert seen == ["security breaches or data leaks for https://acme.com"]


# --- the offline fixture path ----------------------------------------------


def test_fixture_scrape_renders_a_checked_in_security_page() -> None:
    markdown = fixture_scrape("https://acme.com/security")
    assert "# Security at Acme Corp" in markdown
    assert "TLS 1.3" in markdown
    assert "console.log" not in markdown  # <script> is dropped


def test_fixture_scrape_returns_the_typescript_fallback_for_an_unknown_vendor() -> None:
    assert fixture_scrape("https://nobody-has-a-fixture.example/security") == NO_DOCS


def test_fixture_search_matches_on_the_host_named_in_the_query() -> None:
    results = fixture_search("security breaches or data leaks for https://acme.com")
    assert any("breach" in r.lower() for r in results)


def test_fixture_search_falls_back_to_the_default_entry() -> None:
    results = fixture_search("security breaches or data leaks for https://unknown.example")
    assert results
    assert all("no " in r.lower() for r in results)


def test_html_to_markdown_keeps_heading_levels() -> None:
    markdown = html_to_markdown("<h1>Title</h1><h2>Sub</h2><p>Body text.</p>")
    assert markdown.splitlines()[0] == "# Title"
    assert "## Sub" in markdown
    assert "Body text." in markdown


def test_the_two_shipped_vendor_fixtures_are_a_contrasting_pair() -> None:
    """acme.com fails the baseline, northwind-secure.example clears it - the
    keyless demo needs both a bad and a good vendor to be worth reading."""
    from services.compliance import run_compliance_check

    assert len(run_compliance_check(fixture_scrape("https://acme.com/security"))) == 4
    assert run_compliance_check(fixture_scrape("https://northwind-secure.example/security")) == []


# --- the live clients, against a mock transport -----------------------------


def test_firecrawl_scraper_posts_the_documented_request() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = httpx.Response(200, content=request.content).json()
        return httpx.Response(200, json={"success": True, "data": {"markdown": "# Security"}})

    scraper = FirecrawlScraper(
        "fc-test", client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    assert scraper("https://acme.com/security") == "# Security"
    assert seen["url"] == "https://api.firecrawl.dev/v2/scrape"
    assert seen["auth"] == "Bearer fc-test"
    assert seen["body"] == {"url": "https://acme.com/security", "formats": ["markdown"]}


@pytest.mark.parametrize(
    "payload",
    [
        {"success": True, "data": {"markdown": None}},
        {"success": False, "error": "not found"},
        {},
    ],
    ids=["null-markdown", "unsuccessful", "empty"],
)
def test_firecrawl_scraper_falls_back_when_markdown_is_missing(payload: dict) -> None:
    transport = httpx.MockTransport(lambda _request: httpx.Response(200, json=payload))
    scraper = FirecrawlScraper("fc-test", client=httpx.Client(transport=transport))
    assert scraper("https://acme.com/security") == NO_DOCS


def test_firecrawl_scraper_degrades_to_the_fixture_when_the_call_raises() -> None:
    """The offline-fallback invariant applied to a service call, not an LLM."""

    def boom(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("network unreachable")

    scraper = FirecrawlScraper(
        "fc-test", client=httpx.Client(transport=httpx.MockTransport(boom))
    )
    assert "Acme Corp" in scraper("https://acme.com/security")


def test_tavily_searcher_posts_the_documented_request() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = httpx.Response(200, content=request.content).json()
        return httpx.Response(200, json={"results": [{"content": "a"}, {"content": "b"}]})

    searcher = TavilySearcher(
        "tvly-test", client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    assert searcher("breaches for acme") == ["a", "b"]
    assert seen["url"] == "https://api.tavily.com/search"
    assert seen["auth"] == "Bearer tvly-test"
    assert seen["body"] == {"query": "breaches for acme", "search_depth": "advanced"}


def test_tavily_searcher_degrades_to_the_fixture_when_the_call_raises() -> None:
    def boom(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow")

    searcher = TavilySearcher(
        "tvly-test", client=httpx.Client(transport=httpx.MockTransport(boom))
    )
    assert searcher("security breaches or data leaks for https://acme.com")


# --- key-driven selection ---------------------------------------------------


def test_make_scraper_and_make_searcher_are_offline_without_keys() -> None:
    assert make_scraper() is fixture_scrape
    assert make_searcher() is fixture_search


def test_make_scraper_and_make_searcher_go_live_with_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FIRECRAWL_API_KEY", "fc-test")
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    assert isinstance(make_scraper(), FirecrawlScraper)
    assert isinstance(make_searcher(), TavilySearcher)
