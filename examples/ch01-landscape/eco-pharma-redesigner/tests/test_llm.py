"""Seam tests: fixture replay, env-driven selection, and the never-crash rule.

These have no TypeScript counterpart - the TS suite mocks the `ai` module
instead. They exist because `src/llm.py` is where this port's offline-fallback
invariant lives, and an untested invariant is a wish.
"""

from __future__ import annotations

import pytest
from llm import DEFAULT_MODEL, CannedLlm, GeminiLlm, canned, make_llm, model_name
from schemas import EsgOutput, FinalReport, VisionOutput

KEYS = ("GOOGLE_API_KEY", "GEMINI_API_KEY")


@pytest.fixture(autouse=True)
def _no_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    """Offline by default, even on a developer machine with real keys exported."""
    for key in KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)


def test_canned_returns_a_validated_instance_per_schema() -> None:
    assert isinstance(canned(VisionOutput), VisionOutput)
    assert isinstance(canned(EsgOutput), EsgOutput)
    assert isinstance(canned(FinalReport), FinalReport)


def test_canned_fixture_is_internally_consistent() -> None:
    """Every rejected material in the report came from the ESG proposals, and
    the approved one did too - the offline run has to tell one coherent story."""
    proposed = {p.material for p in canned(EsgOutput).proposed_alternatives}
    report = canned(FinalReport)
    assert {r.material for r in report.rejected_proposals} <= proposed
    assert report.approved_redesign.material in proposed


def test_canned_is_deterministic() -> None:
    assert canned(VisionOutput) == canned(VisionOutput)


def test_canned_raises_for_an_unknown_schema() -> None:
    class Unknown(VisionOutput):
        pass

    with pytest.raises(KeyError):
        canned(Unknown)


def test_make_llm_is_offline_without_a_key() -> None:
    llm = make_llm()
    assert isinstance(llm, CannedLlm)
    assert llm.live is False


@pytest.mark.parametrize("key", KEYS)
def test_make_llm_goes_live_when_either_key_is_set(
    key: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(key, "test-key-not-used")
    llm = make_llm()
    assert isinstance(llm, GeminiLlm)
    assert llm.live is True


def test_live_call_failure_falls_back_to_the_same_fixture(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Key present but the call raises -> identical output to the offline run.
    No network here: the client is replaced with one that always explodes."""
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-used")
    llm = make_llm()
    assert isinstance(llm, GeminiLlm)

    class Boom:
        class models:  # noqa: N801 - mirrors the SDK's attribute shape
            @staticmethod
            def generate_content(**_kwargs: object) -> object:
                raise RuntimeError("provider is down")

    monkeypatch.setattr(llm, "_client", Boom)
    assert llm.generate_object(VisionOutput, "anything") == canned(VisionOutput)


def test_model_name_defaults_to_the_typescript_model_and_is_overridable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert model_name() == DEFAULT_MODEL == "gemini-2.5-flash-lite"
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-pro")
    assert model_name() == "gemini-2.5-pro"
