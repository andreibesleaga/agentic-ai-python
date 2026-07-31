"""The LLM seam (ch05 memory-data) — the ONE interface between this example
and OpenAI, and the reason the whole demo runs with no API key.

Two touchpoints, one invariant. The TypeScript original calls the Vercel AI
SDK's `generateObject` (structured generation) and `embed` (vectors); this
port calls the official `openai` SDK directly — JSON-schema `response_format`
for the first, `/v1/embeddings` for the second — and wraps both in the same
three-branch rule used everywhere in this repo:

  - key present                     -> real provider call;
  - key absent                      -> deterministic offline output;
  - key present but the call raises -> the SAME deterministic offline output.

The offline embedding is the load-bearing piece. `pseudo_embedding` is a pure
function of its input text (feature hashing, then L2-normalise), so cosine
similarity between two texts is *exactly* reproducible run to run. That is
what lets `tests/test_memory.py` assert on real similarity numbers without a
network call, and what makes the offline demo's ranking meaningful rather
than arbitrary.
"""

from __future__ import annotations

import hashlib
import math
import os
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

# Default model ids mirror the TypeScript original; both are env-overridable.
DEFAULT_CHAT_MODEL = "gpt-4o-mini"
DEFAULT_EMBEDDING_MODEL = "text-embedding-3-small"

# `text-embedding-3-small` returns 1536 dimensions; the offline stand-in
# matches so nothing downstream can tell which lane produced a vector.
EMBEDDING_DIM = 1536

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def has_api_key() -> bool:
    """True when a real OpenAI call is possible. Read from the environment on
    every call so tests can monkeypatch without import-order games."""
    return bool(os.environ.get("OPENAI_API_KEY"))


def chat_model() -> str:
    return os.environ.get("OPENAI_MODEL", DEFAULT_CHAT_MODEL)


def embedding_model() -> str:
    return os.environ.get("OPENAI_EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)


def _client() -> Any:
    from openai import OpenAI

    return OpenAI(api_key=os.environ["OPENAI_API_KEY"])


# ---------------------------------------------------------
# Embeddings — `embed` in the TypeScript original
# ---------------------------------------------------------


def _features(text: str) -> Iterator[str]:
    """The features hashed into the offline vector: whole words, plus character
    trigrams over the normalised text. Words carry the topical signal;
    trigrams keep near-misses ("graph"/"graphs", "score"/"scoring") from being
    perfectly orthogonal, the way a real embedding would not be."""
    words = _TOKEN_RE.findall(text.lower())
    for word in words:
        yield f"w:{word}"
    squashed = " ".join(words)
    for i in range(len(squashed) - 2):
        yield f"3:{squashed[i : i + 3]}"


def pseudo_embedding(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """Deterministic stand-in for a real embedding, via the hashing trick.

    Every feature (see :func:`_features`) is hashed into one of `dim` buckets,
    with its sign taken from a further bit of the same digest; the vector is
    then L2-normalised. Properties that matter here:

      - **pure**: same text in, byte-identical vector out, forever;
      - **normalised**: `cosine_similarity(v, v) == 1.0` exactly;
      - **lexically meaningful**: texts sharing vocabulary land in shared
        buckets and score higher, so the offline retrieval demo ranks
        sensibly instead of returning noise.

    It is *not* semantic — "car" and "automobile" share only incidental
    trigrams here, where a real embedding would put them next to each other.
    That is the honest limit of running this example without a key.
    """
    vector = [0.0] * dim
    for feature in _features(text):
        digest = hashlib.sha256(feature.encode("utf-8")).digest()
        bucket = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if digest[4] & 1 else -1.0
        vector[bucket] += sign

    norm = math.sqrt(sum(v * v for v in vector))
    if norm == 0.0:
        return vector  # empty / punctuation-only text -> the zero vector
    return [v / norm for v in vector]


def embed_text(text: str) -> list[float]:
    """Embed `text`, falling back to :func:`pseudo_embedding` with no key and
    on any provider error."""
    if not has_api_key():
        return pseudo_embedding(text)
    try:
        response = _client().embeddings.create(model=embedding_model(), input=text)
        return list(response.data[0].embedding)
    except Exception:  # never let a provider hiccup break the demo
        return pseudo_embedding(text)


# ---------------------------------------------------------
# Structured generation — `generateObject` in the original
# ---------------------------------------------------------

# JSON-Schema keywords OpenAI's strict structured-output mode rejects. They are
# stripped from the wire schema; pydantic still enforces every one of them on
# the response, so the constraint is dropped as a *hint*, never as a check.
_UNSUPPORTED_KEYWORDS = frozenset(
    {
        "default",
        "exclusiveMaximum",
        "exclusiveMinimum",
        "format",
        "maxItems",
        "maxLength",
        "maximum",
        "minItems",
        "minLength",
        "minimum",
        "pattern",
    }
)


def _strict_schema(node: Any) -> Any:
    """Rewrite a pydantic JSON Schema into the strict subset OpenAI accepts:
    unsupported keywords dropped, every object closed and fully required."""
    if isinstance(node, list):
        return [_strict_schema(item) for item in node]
    if not isinstance(node, dict):
        return node

    out: dict[str, Any] = {}
    for key, value in node.items():
        if key in _UNSUPPORTED_KEYWORDS:
            continue
        if key in ("properties", "$defs"):
            out[key] = {name: _strict_schema(sub) for name, sub in value.items()}
        else:
            out[key] = _strict_schema(value)

    if out.get("type") == "object":
        out["additionalProperties"] = False
        out["required"] = list(out.get("properties", {}))
    return out


def openai_json_schema(schema: type[BaseModel]) -> dict[str, Any]:
    """The `response_format.json_schema` payload for a pydantic model."""
    return {
        "name": schema.__name__,
        "strict": True,
        "schema": _strict_schema(schema.model_json_schema()),
    }


@dataclass
class Generated(Generic[T]):
    """What `generateObject` returns in the TypeScript original: the validated
    object plus token usage — here with an explicit `live` flag so callers (and
    the demo banner) can tell which lane produced it."""

    value: T
    total_tokens: int
    live: bool


SYSTEM_PROMPT = "You are a research assistant. Reply with JSON matching the provided schema."


def generate_object(schema: type[T], prompt: str, *, fallback: T) -> Generated[T]:
    """Structured generation against `schema`, or `fallback` when offline.

    `fallback` is supplied by the caller — the same shape as ch03's scripted
    `MockLlm`: the demo owns its offline content, the seam owns the switch.
    """
    if not has_api_key():
        return Generated(value=fallback, total_tokens=0, live=False)
    try:
        response = _client().chat.completions.create(
            model=chat_model(),
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_schema", "json_schema": openai_json_schema(schema)},
        )
        text = response.choices[0].message.content or ""
        value = schema.model_validate_json(text)
        usage = response.usage
        return Generated(
            value=value,
            total_tokens=getattr(usage, "total_tokens", 0) or 0,
            live=True,
        )
    except Exception:  # a bad or failed response is a fallback, not a crash
        return Generated(value=fallback, total_tokens=0, live=False)
