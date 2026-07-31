"""Puts this example's src/ on sys.path so tests can `import llm`, `import
clock`, and `from memory.hybrid_vault import ...` without a packaging/install
step. Same per-example import convention as the other Python ports.
"""

from __future__ import annotations

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
