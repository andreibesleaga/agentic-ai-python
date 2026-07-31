"""Puts this example's src/ on sys.path so tests can `import loop`, `import
llm`, and `import buffer` without a packaging/install step. Same per-example
import convention as every other Python port in this repo (see ch03
patterns-sampler).
"""

from __future__ import annotations

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
