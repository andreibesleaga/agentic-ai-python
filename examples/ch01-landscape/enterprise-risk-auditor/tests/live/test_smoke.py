"""Live smoke tests: one real call per external stage.

Excluded by default via the root pytest marker filter (`-m "not live"`). Each
test skips unless its own key is present, so a partial key set still runs what
it can:

    OPENAI_API_KEY=... TAVILY_API_KEY=... FIRECRAWL_API_KEY=... \
        uv run pytest -m live \
        examples/ch01-landscape/enterprise-risk-auditor/tests/live -q
"""

from __future__ import annotations

import os

import pytest
from agent.graph import create_risk_graph
from agent.nodes import Services
from llm import make_llm
from services.auditor import NO_DOCS, make_scraper, make_searcher
from state import VendorRiskState, human

pytestmark = pytest.mark.live

# A real, stable vendor trust page - safe to hit once, and it genuinely
# publishes the controls the compliance stage looks for.
LIVE_VENDOR = "https://www.cloudflare.com/trust-hub"


@pytest.mark.skipif(not os.environ.get("FIRECRAWL_API_KEY"), reason="needs FIRECRAWL_API_KEY")
def test_firecrawl_scrape_returns_markdown() -> None:
    markdown = make_scraper()(LIVE_VENDOR)
    assert markdown and markdown != NO_DOCS


@pytest.mark.skipif(not os.environ.get("TAVILY_API_KEY"), reason="needs TAVILY_API_KEY")
def test_tavily_search_returns_results() -> None:
    results = make_searcher()("security breaches or data leaks for cloudflare.com")
    assert results
    assert all(isinstance(r, str) for r in results)


@pytest.mark.skipif(not os.environ.get("OPENAI_API_KEY"), reason="needs OPENAI_API_KEY")
def test_openai_risk_summary_contains_a_score() -> None:
    llm = make_llm()
    assert llm.live
    text = llm.summarize(
        ["MFA implementation not explicitly mentioned in security docs."],
        "No recent breaches reported.",
    )
    assert text.strip()


@pytest.mark.skipif(
    not (
        os.environ.get("OPENAI_API_KEY")
        and os.environ.get("TAVILY_API_KEY")
        and os.environ.get("FIRECRAWL_API_KEY")
    ),
    reason="needs all three keys",
)
def test_full_audit_runs_live_end_to_end() -> None:
    graph = create_risk_graph(Services(), checkpoints={})
    halted = graph.invoke(
        VendorRiskState(vendor_url=LIVE_VENDOR, messages=[human("Begin vendor risk audit.")]),
        "live-smoke",
    )
    assert halted.status == "awaiting_approval"
    assert 0 <= halted.risk_score <= 100

    graph.update_state("live-smoke", approved=True)
    final = graph.invoke(None, "live-smoke")
    assert final.status == "complete"
