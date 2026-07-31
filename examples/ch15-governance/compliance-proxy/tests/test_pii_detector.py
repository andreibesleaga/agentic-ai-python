"""Port of `tests/unit/pii-detector.test.ts`.

The patterns are copied from `policies.yml` verbatim — they are printed in the
book, so the test pins the exact regexes as well as the behaviour.
"""

from __future__ import annotations

from domain.types import NamedPattern
from infrastructure.pii_detector import PiiDetector

PATTERNS = [
    NamedPattern(name="email", regex=r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"),
    NamedPattern(name="ssn", regex=r"\b\d{3}-\d{2}-\d{4}\b"),
    NamedPattern(name="phone", regex=r"\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b"),
    NamedPattern(name="credit_card", regex=r"\b\d{4}[- ]?\d{4}[- ]?\d{4}[- ]?\d{4}\b"),
]

detector = PiiDetector(PATTERNS)


def test_detects_email_addresses() -> None:
    matches = detector.detect("Contact john@example.com for details")
    assert len(matches) == 1
    assert (matches[0].type, matches[0].value) == ("email", "john@example.com")


def test_detects_ssns() -> None:
    matches = detector.detect("SSN: 123-45-6789")
    assert len(matches) == 1
    assert matches[0].type == "ssn"


def test_detects_phone_numbers() -> None:
    matches = detector.detect("Call me at 555-123-4567")
    assert len(matches) == 1
    assert matches[0].type == "phone"


def test_detects_credit_card_numbers() -> None:
    matches = detector.detect("Card: 4111 1111 1111 1111")
    assert len(matches) == 1
    assert matches[0].type == "credit_card"


def test_detects_multiple_pii_types_in_one_text() -> None:
    matches = detector.detect("Email john@test.com, SSN 123-45-6789")
    assert len(matches) >= 2
    types = [match.type for match in matches]
    assert "email" in types
    assert "ssn" in types


def test_returns_empty_list_for_clean_text() -> None:
    assert detector.detect("This is a clean message with no PII") == []
