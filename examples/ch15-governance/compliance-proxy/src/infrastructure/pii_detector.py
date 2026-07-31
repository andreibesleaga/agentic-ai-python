"""Regex PII detection. Port of `src/infrastructure/pii-detector.ts`.

The patterns themselves are *not* hard-coded here — they come from the `pii:`
section of `policies.yml`, so adding a passport-number rule is a policy edit,
not a code change.
"""

from __future__ import annotations

import re

from domain.types import NamedPattern, PiiMatch

# `re.ASCII` makes `\d`, `\w` and `\b` mean what they mean in JavaScript
# (ASCII-only), so a pattern authored against the TypeScript proxy behaves
# identically here instead of quietly matching Unicode digits.
PATTERN_FLAGS = re.IGNORECASE | re.ASCII


class PiiDetector:
    def __init__(self, patterns: list[NamedPattern]) -> None:
        self.patterns = [
            (pattern.name, re.compile(pattern.regex, PATTERN_FLAGS)) for pattern in patterns
        ]

    def detect(self, text: str) -> list[PiiMatch]:
        """Every match of every pattern, in pattern order."""
        matches: list[PiiMatch] = []
        for name, regex in self.patterns:
            for found in regex.finditer(text):
                matches.append(PiiMatch(type=name, value=found.group(0)))
        return matches
