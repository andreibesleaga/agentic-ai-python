"""Chapter 5: The Agentic Data Stack — demo runner.

Demonstrates three patterns from ch05 in a single end-to-end pipeline:

    5.2  Ingestion  — NormalizedIngestionResult contract (AgenticIngestionOrchestrator)
    5.3  Validation — pydantic for LLM output + a hand-rolled validator for telemetry
    5.4  Memory     — HybridMemoryVault with alpha/beta/gamma scoring

Run:
    uv run python examples/ch05-agentic-data/memory-data/src/main.py

With no `OPENAI_API_KEY` set the whole pipeline runs offline against the
deterministic template brief and the seeded pseudo-embedding, and always
exits 0.
"""

from __future__ import annotations

import sys
from pathlib import Path

from agent.research_agent import ResearchResult, get_embedding, research_topic
from llm import has_api_key
from memory.hybrid_vault import ALPHA, BETA, GAMMA, HybridMemoryVault

RESEARCH_TOPICS = [
    "vector databases and semantic search",
    "schema validation in LLM pipelines",
    "knowledge graphs for agentic reasoning",
]

RETRIEVAL_QUERY = "hybrid memory scoring with recency decay"


def _load_env() -> None:
    """Mirrors the TypeScript `import 'dotenv/config'`: read this example's own
    .env if one exists. Absent file or absent package -> silent no-op, because
    the offline path needs neither."""
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - python-dotenv is a root dependency
        return
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def _print_banner() -> None:
    print("=" * 60)
    print("  Chapter 5: The Agentic Data Stack")
    print("=" * 60)
    key = "OPENAI_API_KEY set - attempting live calls" if has_api_key() else "no OPENAI_API_KEY"
    print(f"  mode: {key}")
    print()


def _report(result: ResearchResult) -> None:
    """Print one topic's trip through §5.2 ingestion, §5.3 validation and the
    §5.3 telemetry lane."""
    print(f"  Source ID  : {result.ingestion.source_id}")
    print(f"  Type       : {result.ingestion.content_type}")
    # The seam is honest about which lane actually answered: a key that is set
    # but rejected falls back rather than crashing.
    print(f"  Lane       : {'live model' if result.live else 'offline fallback'}")
    print(f"  Category   : {result.brief.category}")
    print(f"  Confidence : {result.brief.confidence_score:.2f}")
    print(f"  Summary    : {result.brief.summary}")
    print("  Key Points :")
    for point in result.brief.key_points:
        print(f"    - {point}")

    completed = next((e for e in result.telemetry if e.event_type == "TASK_COMPLETED"), None)
    if completed is not None:
        print(
            f"  Telemetry  : {completed.event_type} "
            f"| tokens={completed.metrics.tokens_generated:.0f} "
            f"| latency={completed.metrics.latency_ms:.0f}ms"
        )


def _phase_one(vault: HybridMemoryVault) -> None:
    """Research + ingest + store: §5.2 ingestion, §5.3 validation and
    telemetry, §5.4 memory storage."""
    print("PHASE 1: Research, Validate & Store")
    print("-" * 40)

    for topic in RESEARCH_TOPICS:
        print(f'\n[Researching] "{topic}"...')
        result = research_topic(topic)
        _report(result)

        importance = round(result.brief.confidence_score * 10)
        mem_id = vault.store(
            f"{result.brief.topic}: {result.brief.summary}", result.embedding, importance
        )
        print(f"  Stored     : {mem_id} (importance={importance})")


def _phase_two(vault: HybridMemoryVault) -> None:
    """Hybrid memory retrieval: the §5.4 alpha/beta/gamma scoring, with all
    three terms printed so the ranking stays inspectable."""
    print("\n\nPHASE 2: Hybrid Memory Retrieval")
    print("-" * 40)
    print(f'\n[Query] "{RETRIEVAL_QUERY}"\n')
    print(f"Vault contains {vault.size()} memories.")
    print(
        f"Scoring: alpha={ALPHA:.2f} x cosine + beta={BETA:.2f} x recency "
        f"+ gamma={GAMMA:.2f} x importance\n"
    )

    retrieved = vault.retrieve(get_embedding(RETRIEVAL_QUERY), 3)
    for idx, item in enumerate(retrieved, start=1):
        print(f"  #{idx}  Score: {item.hybrid_score:.4f}")
        print(f"       cosine={item.cosine_similarity:.4f}  recency={item.recency_decay:.4f}")
        print(f'       "{item.entry.content[:90]}..."')
        print()


def main() -> int:
    _load_env()
    _print_banner()

    vault = HybridMemoryVault()
    _phase_one(vault)
    _phase_two(vault)

    print("=" * 60)
    print("  Demo complete. See README.md for architecture details.")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
