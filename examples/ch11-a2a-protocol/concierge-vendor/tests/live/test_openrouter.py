"""Opt-in live check of the Vendor's LLM seam. Excluded by the root pytest
config's default `-m "not live"`; run with `-m live` and a real key.

Mirrors the conditional branch of the TypeScript `src/test.ts`: with
`OPENROUTER_API_KEY` set, the artifact text must *differ* from the deterministic
template, which is the only observable proof the live path executed.
"""

from __future__ import annotations

import os

import pytest
from llm import InventoryFacts, summarize_inventory, template_summary

FACTS: InventoryFacts = {"productId": "SKU-42", "inStock": 42, "leadTimeDays": 3}


@pytest.mark.live
def test_live_summary_differs_from_the_template() -> None:
    if not os.environ.get("OPENROUTER_API_KEY"):
        pytest.skip("OPENROUTER_API_KEY not set")

    text = summarize_inventory(FACTS)
    assert text
    assert text != template_summary(FACTS)
