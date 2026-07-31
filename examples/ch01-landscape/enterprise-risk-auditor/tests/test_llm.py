"""The LLM seam. No TypeScript counterpart - the TS suite mocks `generateText`
away, which is exactly the code this port has to own instead.
"""

from __future__ import annotations

import pytest
from llm import (
    BASE_SCORE,
    BREACH_PENALTY,
    DEFAULT_MODEL,
    GAP_WEIGHT,
    SYSTEM_PROMPT,
    OpenAiLlm,
    TemplateLlm,
    breach_signal,
    build_prompt,
    make_llm,
    model_name,
    template_summary,
)

GAPS = ["MFA implementation not explicitly mentioned in security docs."]


def test_make_llm_is_offline_without_a_key() -> None:
    llm = make_llm()
    assert isinstance(llm, TemplateLlm)
    assert llm.live is False


def test_make_llm_goes_live_with_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-used")
    llm = make_llm()
    assert isinstance(llm, OpenAiLlm)
    assert llm.live is True


def test_model_defaults_to_the_typescript_model_and_is_overridable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert model_name() == DEFAULT_MODEL == "gpt-4o"
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4o-mini")
    assert model_name() == "gpt-4o-mini"


def test_prompt_matches_the_typescript_wording() -> None:
    prompt = build_prompt(GAPS, "Nothing reported.")
    assert prompt.startswith("Compliance gaps: MFA implementation")
    assert "Recent breach news: Nothing reported." in prompt
    assert 'Provide the risk score as a plain integer (e.g. "Risk Score: 72")' in prompt
    assert "Senior CISO Auditor" in SYSTEM_PROMPT


def test_prompt_uses_the_typescript_none_found_default() -> None:
    assert "Recent breach news: None found." in build_prompt(GAPS, None)


@pytest.mark.parametrize(
    ("news", "expected"),
    [
        ("Vendor confirmed a data breach affecting 10k records.", True),
        ("Credentials were exposed in a public bucket leak.", True),
        ("No recent data breaches found for this vendor.", False),
        ("No known incidents.", False),
        ("", False),
        (None, False),
    ],
)
def test_breach_signal_ignores_clean_bills_of_health(news: str | None, expected: bool) -> None:
    """The canned search results literally contain the word 'breaches' while
    saying there were none - a naive keyword match would score every vendor."""
    assert breach_signal(news) is expected


def test_template_score_follows_the_published_rule() -> None:
    assert f"Risk Score: {BASE_SCORE}/100" in template_summary([], "No recent breaches found.")
    assert f"Risk Score: {BASE_SCORE + GAP_WEIGHT}/100" in template_summary(GAPS, None)
    assert f"Risk Score: {BASE_SCORE + GAP_WEIGHT + BREACH_PENALTY}/100" in template_summary(
        GAPS, "Confirmed data breach."
    )


def test_template_score_is_capped_at_100() -> None:
    summary = template_summary([f"gap {n}" for n in range(20)], "Confirmed data breach.")
    assert "Risk Score: 100/100" in summary


def test_template_is_deterministic() -> None:
    assert template_summary(GAPS, "x") == template_summary(GAPS, "x")


def test_template_names_every_gap_so_the_score_is_explainable() -> None:
    summary = template_summary(GAPS, None)
    assert GAPS[0] in summary
    assert "1 unmet baseline control(s)" in summary


def test_live_failure_falls_back_to_the_same_template(monkeypatch: pytest.MonkeyPatch) -> None:
    """Key present but the call raises -> identical output to the offline run.
    No network here: the client is replaced with one that always explodes."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-used")
    llm = make_llm()
    assert isinstance(llm, OpenAiLlm)

    class Boom:
        class chat:  # noqa: N801 - mirrors the SDK's attribute shape
            class completions:  # noqa: N801
                @staticmethod
                def create(**_kwargs: object) -> object:
                    raise RuntimeError("provider is down")

    monkeypatch.setattr(llm, "_client", Boom)
    assert llm.summarize(GAPS, None) == template_summary(GAPS, None)


def test_empty_live_response_also_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-used")
    llm = make_llm()

    class Empty:
        class chat:  # noqa: N801
            class completions:  # noqa: N801
                @staticmethod
                def create(**_kwargs: object) -> object:
                    message = type("M", (), {"content": None})()
                    choice = type("C", (), {"message": message})()
                    return type("R", (), {"choices": [choice]})()

    monkeypatch.setattr(llm, "_client", Empty)
    assert llm.summarize(GAPS, None) == template_summary(GAPS, None)
