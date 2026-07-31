"""The offline router: every row of the keyword table, plus the table's own
invariants. This is the port of the TypeScript `triage.test.ts` cases - there
the four classifications came from a mocked LLM, here they come from the table
that runs when no LLM is available.
"""

from __future__ import annotations

import pytest
from routing import (
    BASE_CONFIDENCE,
    DEFAULT_DOMAIN,
    MAX_CONFIDENCE,
    NO_MATCH_CONFIDENCE,
    PER_KEYWORD_CONFIDENCE,
    ROUTING_KEYWORDS,
    TRIAGE_SYSTEM_PROMPT,
    route_by_keywords,
)

EVERY_KEYWORD = [
    (domain, keyword) for domain, keywords in ROUTING_KEYWORDS.items() for keyword in keywords
]


@pytest.mark.parametrize(("domain", "keyword"), EVERY_KEYWORD, ids=[k for _, k in EVERY_KEYWORD])
def test_every_keyword_routes_to_its_own_domain(domain: str, keyword: str) -> None:
    assert route_by_keywords(f"Hello, {keyword} please").domain == domain


def test_no_keyword_is_a_substring_of_another() -> None:
    """Substring matching means an overlapping pair would double-count or
    silently steal another domain's vote."""
    words = [keyword for _, keyword in EVERY_KEYWORD]
    overlaps = [(a, b) for a in words for b in words if a != b and a in b]
    assert overlaps == []


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        # The four TypeScript triage.test.ts messages, on this port's domains.
        ("My laptop screen is cracked", "technical"),  # was "hardware"
        ("I want a refund for my last order", "billing"),
        ("I need a technician to fix my tablet", "technical"),  # was "scheduling"
        ("What's my warranty status?", "triage"),  # was "faq"
    ],
)
def test_typescript_triage_cases(message: str, expected: str) -> None:
    assert route_by_keywords(message).domain == expected


def test_routing_is_case_insensitive() -> None:
    assert route_by_keywords("REFUND MY ORDER").domain == "billing"


def test_unmatched_message_goes_to_the_generalist() -> None:
    decision = route_by_keywords("hello there")
    assert decision.domain == DEFAULT_DOMAIN
    assert decision.confidence == NO_MATCH_CONFIDENCE
    assert decision.summary == "no routing keyword matched"


def test_decision_reports_why_and_who() -> None:
    decision = route_by_keywords("My laptop screen is cracked")
    assert decision.source == "keywords"
    assert decision.summary == "matched cracked, screen"


def test_confidence_grows_with_the_number_of_matches_and_is_capped() -> None:
    one = route_by_keywords("refund")
    two = route_by_keywords("refund for my order")
    assert one.confidence == round(BASE_CONFIDENCE + PER_KEYWORD_CONFIDENCE, 2)
    assert two.confidence == round(BASE_CONFIDENCE + 2 * PER_KEYWORD_CONFIDENCE, 2)
    many = route_by_keywords("refund the payment on the invoice for my order, per your policy")
    assert many.confidence == MAX_CONFIDENCE


def test_the_loudest_domain_wins_a_mixed_message() -> None:
    # One billing word, two technical ones.
    assert route_by_keywords("my order arrived with a cracked screen").domain == "technical"


def test_ties_break_toward_the_first_domain_in_the_table() -> None:
    assert next(iter(ROUTING_KEYWORDS)) == "billing"
    assert route_by_keywords("my order needs a repair").domain == "billing"


def test_triage_prompt_offers_exactly_the_routable_domains() -> None:
    """The prompt quotes every domain the supervisor can dispatch to, and none
    of the TypeScript original's retired ones - a model told to answer "faq"
    would fall straight through to the keyword table."""
    for domain in ROUTING_KEYWORDS:
        assert f'"{domain}"' in TRIAGE_SYSTEM_PROMPT
    for retired in ("hardware", "scheduling", "faq"):
        assert f'"{retired}"' not in TRIAGE_SYSTEM_PROMPT
