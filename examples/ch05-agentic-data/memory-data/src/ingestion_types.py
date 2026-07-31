"""Uniform contract returned from every ingestion backend.

Agents consume this shape regardless of the original source type: a scraped
web page, a parsed PDF, or — as in this demo — content the model itself
generated. Mirrors the `NormalizedIngestionResult` interface from ch05 §5.2.

(The TypeScript file is `src/types.ts`; the Python port is named
`ingestion_types.py` because `src/` sits on `sys.path` and a module called
`types` would shadow the standard library's.)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

ContentType = Literal["web", "document", "generated", "unknown"]


@dataclass(frozen=True)
class NormalizedIngestionResult:
    source_id: str
    content_type: ContentType
    raw_markdown: str
    extraction_timestamp: float  # Unix ms
    metadata: dict[str, Any] = field(default_factory=dict)
    confidence_score: float | None = None
