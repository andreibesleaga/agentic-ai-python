"""The offline-fallback invariant of the `llm.py` seam.

Not a port of anything in the TypeScript original (whose proposer fallback is
only exercised implicitly); it pins the house rule that this repo's LLM seam
must satisfy: key absent -> deterministic offline path, key present but the call
fails -> the SAME offline path, never a raised exception and never a leaked
provider error.
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import llm
import pytest
from propose import SCRIPTED_PLANS, make_llm_proposer


def test_no_key_means_not_live_and_no_call(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert llm.is_live() is False
    assert llm.api_key() is None
    assert asyncio.run(llm.complete_json("sys", "user")) is None


def test_key_present_means_live(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    assert llm.is_live() is True
    assert llm.model_id() == llm.DEFAULT_MODEL
    monkeypatch.setenv("OPENROUTER_MODEL", "some/other-model")
    assert llm.model_id() == "some/other-model"


def test_provider_failure_degrades_to_none_instead_of_raising(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")

    async def boom(*args: Any, **kwargs: Any) -> Any:
        raise httpx.ConnectError("no network in tests")

    monkeypatch.setattr(httpx.AsyncClient, "post", boom)
    assert asyncio.run(llm.complete_json("sys", "user")) is None


def test_llm_proposer_falls_back_to_the_scripted_plans(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    propose = make_llm_proposer()
    plan = asyncio.run(propose("test goal"))
    assert plan == SCRIPTED_PLANS[0]

    # A key IS set but the provider errors out: the SAME proposer's fallback
    # advances to the next scripted plan, so the loop still converges.
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")

    async def boom(*args: Any, **kwargs: Any) -> Any:
        raise httpx.ConnectError("no network in tests")

    monkeypatch.setattr(httpx.AsyncClient, "post", boom)
    from loop import Rejection

    plan_after_error = asyncio.run(propose("test goal", Rejection(reason="schema-invalid")))
    assert plan_after_error == SCRIPTED_PLANS[1]
