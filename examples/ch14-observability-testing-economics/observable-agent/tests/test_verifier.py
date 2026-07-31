"""Port of the TypeScript `tests/verifier.test.ts` — §14.6 Verifier Agent.

Four replies, four deterministic verdicts. The last two matter most: a
verifier that answers something unexpected must still produce a verdict, not
an exception.
"""

from __future__ import annotations

from fakes import make_fake_verifier_client
from verifier import verify


def test_pass_reply_returns_pass_true_with_verifier_pass_reason() -> None:
    v = verify("goal", "candidate", make_fake_verifier_client("PASS"))
    assert v.pass_ is True
    assert v.reason == "verifier-pass"


def test_reject_reply_returns_pass_false_with_the_models_reason() -> None:
    v = verify("goal", "candidate", make_fake_verifier_client("REJECT: hallucinated facts"))
    assert v.pass_ is False
    assert v.reason == "hallucinated facts"


def test_non_pass_non_reject_reply_is_a_reject_with_the_raw_text_as_reason() -> None:
    # Defensive: a misbehaving verifier still produces a deterministic verdict.
    v = verify("goal", "candidate", make_fake_verifier_client("maybe?"))
    assert v.pass_ is False
    assert v.reason == "maybe?"


def test_empty_content_block_is_a_reject_with_reason_empty() -> None:
    v = verify("goal", "candidate", make_fake_verifier_client(""))
    assert v.pass_ is False
    assert v.reason == "empty"
