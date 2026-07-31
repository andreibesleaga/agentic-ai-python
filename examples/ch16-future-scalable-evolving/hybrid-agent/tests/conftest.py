"""Puts this example's src/ on sys.path so tests can `import orchestrator`,
`import llm`, and `from schemas import Plan` without a packaging/install step.
Establishes the per-example import convention other Python ports reuse.
"""

from __future__ import annotations

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
