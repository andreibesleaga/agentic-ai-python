"""Puts this example's src/ on sys.path so tests can `import llm`, `from
agent.graph import ...`, and `from services.auditor import ...` without a
packaging/install step. Also strips every provider key from the environment for
the offline suite, so it stays keyless even on a developer machine that has real
keys exported - `tests/live/` is exempt, since that is the suite that needs them.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

PROVIDER_KEYS = ("OPENAI_API_KEY", "OPENAI_MODEL", "TAVILY_API_KEY", "FIRECRAWL_API_KEY")


@pytest.fixture(autouse=True)
def _keyless_env(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    if request.path.parent.name == "live":
        return
    for key in PROVIDER_KEYS:
        monkeypatch.delenv(key, raising=False)
