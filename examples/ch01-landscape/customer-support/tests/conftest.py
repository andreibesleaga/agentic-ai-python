"""Puts this example's src/ on sys.path so tests can `import llm`, `import
supervisor`, and `from workers import ...` without a packaging/install step.
Establishes the per-example import convention other Python ports reuse.
"""

from __future__ import annotations

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
