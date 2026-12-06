"""Ch16 §16.7 — runtime configuration.

Hard caps come from PRD §16.7.1 acceptance (c). Defaults are tuned for an
educational demo; tests override them by building a :class:`HybridContext`
directly, and the CLI overrides them from the environment.

The environment is read exactly once, in :meth:`Config.from_env`, called from
``main()``. Nothing below this module reads ``os.environ`` — everything is
passed down. That is what makes the whole example testable without
monkeypatching.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# Same default as the TypeScript original: OpenRouter's rolling alias for the newest Gemini Flash.
DEFAULT_MODEL = "~google/gemini-flash-latest"

DEFAULT_TOKEN_BUDGET = 20_000
DEFAULT_MAX_ITER = 5

# The Python MCP server serves Streamable HTTP under /mcp (the SDK's default
# path), so the endpoint carries the path where the TS default did not.
DEFAULT_MCP_ENDPOINT = "http://127.0.0.1:8080/mcp"

DEFAULT_REFLECTIONS_PATH = "./reflections.jsonl"

# One of the three UUIDs the seeder writes into the orders table. Used by the
# CLI's default goal and by the offline planner.
DEMO_CUSTOMER_ID = "00000000-0000-0000-0000-000000000001"


def _positive_int(raw: str | None, default: int) -> int:
    """Mirror the TS `Math.max(1, parseInt(x) || default)` clamp: an unset,
    unparseable or zero value falls back to the default, and the result is
    never below 1."""
    try:
        value = int(raw) if raw else default
    except ValueError:
        value = default
    return max(1, value or default)


@dataclass(frozen=True)
class Config:
    """Everything the CLI needs, resolved once and then immutable."""

    api_key: str | None
    model: str
    token_budget: int
    max_iter: int
    mcp_endpoint: str
    reflections_path: str

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Config:
        """Build a config from a mapping (defaults to the real environment).

        Passing the mapping in keeps this testable without touching global
        state — no monkeypatching of ``os.environ`` anywhere in the suite.
        """
        source = os.environ if env is None else env
        return cls(
            api_key=source.get("OPENROUTER_API_KEY") or None,
            model=source.get("OPENROUTER_MODEL") or DEFAULT_MODEL,
            token_budget=_positive_int(source.get("TOKEN_BUDGET"), DEFAULT_TOKEN_BUDGET),
            max_iter=_positive_int(source.get("MAX_ITER"), DEFAULT_MAX_ITER),
            mcp_endpoint=source.get("MCP_ENDPOINT") or DEFAULT_MCP_ENDPOINT,
            reflections_path=source.get("REFLECTIONS_PATH") or DEFAULT_REFLECTIONS_PATH,
        )
