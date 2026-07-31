"""Puts this example's src/ on sys.path so tests can `import domain.types`,
`from adapters.langgraph_agent import ...` and so on without a packaging/install
step. Same per-example import convention every other Python port uses.
"""

from __future__ import annotations

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
