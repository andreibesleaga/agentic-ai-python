"""The Gemini seam (ch01 eco-pharma-redesigner) - the ONE interface between the
pipeline and a model.

Two implementations sit behind :class:`VisionLlm`:
  - :class:`GeminiLlm`: real multimodal calls via the official `google-genai`
    SDK, with the pydantic schema passed as Gemini's `response_schema` so the
    model is constrained at generation time (the TypeScript original gets the
    same effect from the Vercel AI SDK's `generateObject` + zod).
  - :class:`CannedLlm`: replays `fixtures/analysis.json` - zero network, zero
    randomness, zero clock - so the demo and every offline test are reproducible.

:func:`make_llm` picks between them on `GOOGLE_API_KEY` / `GEMINI_API_KEY`. The
offline-fallback invariant this repo enforces everywhere:

  key absent            -> canned fixture
  key present, call ok  -> real Gemini output
  key present, call FAILS-> the SAME canned fixture (never crash, never leak the
                            provider error into the pipeline)

That last line is what makes a book example runnable on a plane, behind a
corporate proxy, or with an expired key.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

# The model id is the TypeScript original's: google('gemini-2.5-flash-lite').
DEFAULT_MODEL = "gemini-2.5-flash-lite"

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def model_name() -> str:
    """Read on each call so tests can monkeypatch env without import-order games."""
    return os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL


def canned(schema: type[T]) -> T:
    """The deterministic analysis fixture, keyed by the schema being asked for.

    One file holds all three stages of the canned run, so the offline pipeline
    tells a single coherent story (pulp and PP get rejected, Alu-Alu survives).
    """
    raw = json.loads((FIXTURES / "analysis.json").read_text(encoding="utf-8"))
    section = raw.get(schema.__name__)
    if section is None:
        raise KeyError(f"fixtures/analysis.json has no canned section for {schema.__name__}")
    return schema.model_validate(section)


class VisionLlm(Protocol):
    """One method: ask for an instance of `schema`, optionally showing an image."""

    @property
    def live(self) -> bool:
        """True = talking to real Gemini; False = replaying the fixture."""
        ...

    def generate_object(self, schema: type[T], prompt: str, image: bytes | None = None) -> T: ...


class CannedLlm:
    """Offline implementation: ignores the prompt, returns the fixture."""

    live = False

    def generate_object(self, schema: type[T], prompt: str, image: bytes | None = None) -> T:
        return canned(schema)


class GeminiLlm:
    """Live implementation: `google-genai`, one `generate_content` per agent.

    The image is sent as an inline base64 part (`Part.from_bytes`) in the same
    request as the text - the one-shot multimodal call Chapter 1 describes, not
    a separate upload step.
    """

    live = True

    def __init__(self, api_key: str | None = None) -> None:
        from google import genai

        key = api_key or os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")
        self._client = genai.Client(api_key=key)

    def generate_object(self, schema: type[T], prompt: str, image: bytes | None = None) -> T:
        from google.genai import types

        contents: list[object] = [prompt]
        if image is not None:
            contents.append(types.Part.from_bytes(data=image, mime_type="image/png"))

        try:
            response = self._client.models.generate_content(
                model=model_name(),
                contents=contents,
                config={
                    "response_mime_type": "application/json",
                    "response_schema": schema,
                },
            )
            parsed = response.parsed
            if isinstance(parsed, schema):
                return parsed
            # Some model/SDK combinations hand back the raw JSON text only.
            return schema.model_validate_json(response.text or "")
        except Exception:
            # The offline-fallback invariant: a live failure degrades to the same
            # deterministic output an offline run would produce.
            return canned(schema)


def make_llm() -> VisionLlm:
    """`GeminiLlm` when a Google key is present, else `CannedLlm`. One line -
    and the whole pipeline runs identically offline and live."""
    if os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY"):
        try:
            return GeminiLlm()
        except Exception:
            # A malformed key or a missing SDK must not stop the demo.
            return CannedLlm()
    return CannedLlm()
