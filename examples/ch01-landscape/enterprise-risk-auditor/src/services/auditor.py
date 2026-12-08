"""External intelligence gathering (port of `lib/services/auditor.ts`).

Two third-party calls, both over plain `httpx` instead of a vendor SDK:

  - **Firecrawl** `POST /v2/scrape` - renders the vendor's `/security` page to
    markdown (the TS original calls `Firecrawl.scrape(url, {formats:['markdown']})`).
    Firecrawl retired the v1 API on 10 December 2026; v2 takes the same request
    and returns the same reply for this call.
  - **Tavily** `POST /search` - looks for breach/leak coverage about the vendor
    (the TS original calls `tavily().search(query, {searchDepth:'advanced'})`).

Each has a fixture twin that reads from `fixtures/` instead of the network, and
:func:`make_scraper` / :func:`make_searcher` pick between them on the presence of
an API key. A live call that raises falls back to its fixture twin, so a flaky
network degrades the audit's inputs instead of killing the run - the same
offline-fallback invariant the LLM seam uses.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

import httpx

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"

FIRECRAWL_BASE_URL = "https://api.firecrawl.dev/v2"
TAVILY_BASE_URL = "https://api.tavily.com"

NO_DOCS = "No security docs found."

# `url -> markdown` and `query -> result snippets`: the two seams the pipeline
# knows about. Everything below is one of these two shapes.
Scraper = Callable[[str], str]
Searcher = Callable[[str], list[str]]


@dataclass(frozen=True)
class Intelligence:
    """What the research stage collects: security docs + breach coverage."""

    docs: str
    news: str


# --- offline twins ----------------------------------------------------------


class _MarkdownExtractor(HTMLParser):
    """Minimal HTML -> markdown, standing in for Firecrawl's renderer.

    Enough for the checked-in fixtures: headings become `#` lines, block
    elements become paragraphs, `script`/`style` are dropped. Not a general
    HTML converter - this is a book example, and the real path uses Firecrawl.
    """

    _SKIP = {"script", "style", "head"}
    _HEADINGS = {"h1": "#", "h2": "##", "h3": "###", "h4": "####"}

    def __init__(self) -> None:
        super().__init__()
        self._blocks: list[str] = []
        self._buffer: list[str] = []
        self._prefix = ""
        self._skipping = 0

    def handle_starttag(self, tag: str, attrs: object) -> None:
        if tag in self._SKIP:
            self._skipping += 1
        elif tag in self._HEADINGS or tag in {"p", "li", "div", "section", "tr"}:
            self._flush()
            self._prefix = f"{self._HEADINGS[tag]} " if tag in self._HEADINGS else ""

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP:
            self._skipping = max(0, self._skipping - 1)
        elif tag in self._HEADINGS or tag in {"p", "li", "div", "section", "tr"}:
            self._flush()

    def handle_data(self, data: str) -> None:
        if not self._skipping and data.strip():
            self._buffer.append(data.strip())

    def _flush(self) -> None:
        if self._buffer:
            self._blocks.append(self._prefix + " ".join(self._buffer))
            self._buffer = []
        self._prefix = ""

    def markdown(self) -> str:
        self._flush()
        return "\n\n".join(self._blocks)


def html_to_markdown(html: str) -> str:
    parser = _MarkdownExtractor()
    parser.feed(html)
    parser.close()
    return parser.markdown()


def _host(url: str) -> str:
    """`https://acme.com/security` -> `acme.com`; bare hosts pass through."""
    parsed = urlparse(url if "//" in url else f"//{url}")
    return (parsed.netloc or parsed.path).split("/")[0].removeprefix("www.")


def fixture_scrape(url: str) -> str:
    """Offline Firecrawl: `fixtures/security_pages/<host>.html` -> markdown.

    An unknown vendor returns the exact string the TS original falls back to
    when Firecrawl comes back empty, so downstream behaviour is identical.
    """
    page = FIXTURES / "security_pages" / f"{_host(url)}.html"
    if not page.is_file():
        return NO_DOCS
    return html_to_markdown(page.read_text(encoding="utf-8"))


def fixture_search(query: str) -> list[str]:
    """Offline Tavily: canned result snippets, matched on any host named in the
    query, else the `default` entry."""
    canned: dict[str, list[str]] = json.loads(
        (FIXTURES / "search_results.json").read_text(encoding="utf-8")
    )
    for host, results in canned.items():
        if host != "default" and host in query:
            return list(results)
    return list(canned["default"])


# --- live clients -----------------------------------------------------------


class FirecrawlScraper:
    """`POST {base}/scrape` with `{"url": ..., "formats": ["markdown"]}`."""

    def __init__(
        self,
        api_key: str,
        base_url: str = FIRECRAWL_BASE_URL,
        client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._client = client or httpx.Client(timeout=60.0)

    def __call__(self, url: str) -> str:
        try:
            response = self._client.post(
                f"{self._base_url}/scrape",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"url": url, "formats": ["markdown"]},
            )
            response.raise_for_status()
            payload = response.json()
        except Exception:
            return fixture_scrape(url)
        # Firecrawl replies {"success": true, "data": {"markdown": "..."}}.
        markdown = (payload.get("data") or {}).get("markdown")
        if not payload.get("success", True) or not markdown:
            return NO_DOCS
        return str(markdown)


class TavilySearcher:
    """`POST {base}/search` with `{"query": ..., "search_depth": "advanced"}`."""

    def __init__(
        self,
        api_key: str,
        base_url: str = TAVILY_BASE_URL,
        client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._client = client or httpx.Client(timeout=60.0)

    def __call__(self, query: str) -> list[str]:
        try:
            response = self._client.post(
                f"{self._base_url}/search",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"query": query, "search_depth": "advanced"},
            )
            response.raise_for_status()
            payload = response.json()
        except Exception:
            return fixture_search(query)
        return [str(r.get("content", "")) for r in payload.get("results", [])]


# --- selection + the stage itself -------------------------------------------


def make_scraper() -> Scraper:
    key = os.environ.get("FIRECRAWL_API_KEY")
    return FirecrawlScraper(key) if key else fixture_scrape


def make_searcher() -> Searcher:
    key = os.environ.get("TAVILY_API_KEY")
    return TavilySearcher(key) if key else fixture_search


def gather_intelligence(
    url: str,
    scrape: Scraper | None = None,
    search: Searcher | None = None,
) -> Intelligence:
    """Stage 1's real work: scrape `<url>/security`, then search for breaches.

    Sequential, matching the TypeScript original - the two calls are independent
    and could run concurrently, but Chapter 1's point is the naive pipeline.
    """
    scrape = scrape or make_scraper()
    search = search or make_searcher()

    docs = scrape(f"{url}/security") or NO_DOCS
    news = search(f"security breaches or data leaks for {url}")
    return Intelligence(docs=docs, news="\n".join(news))
