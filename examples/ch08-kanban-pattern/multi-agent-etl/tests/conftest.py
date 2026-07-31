"""Puts this example's src/ on sys.path so tests can `import llm`, `import
kanban`, and `from pipeline import ...` without a packaging/install step.
The per-example import convention this repo's ports reuse (ch03 verbatim).
"""

from __future__ import annotations

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
