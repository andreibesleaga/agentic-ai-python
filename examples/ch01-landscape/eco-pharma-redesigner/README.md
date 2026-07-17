# Eco-Pharma Redesigner

Chapter 1 — [`The Agentic AI Landscape`](../../ch01-landscape/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch01-landscape/eco-pharma-redesigner`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch01-landscape/eco-pharma-redesigner).

Planned stack: **google-genai**.

## What it demonstrates

A Gemini vision one-shot analysis of pharmaceutical packaging (inline base64 image): the `google-genai` SDK sends the image plus a prompt in a single call and returns a structured sustainability/compliance readout. Illustrates the tightly-coupled, synchronous "PoC Trap" sequential pipeline the chapter warns against.

## Simplifications vs the TypeScript version

- Single-shot Python script replaces the Bun + Vercel AI SDK pipeline — no Next.js UI.
- Offline mode replays a canned analysis JSON fixture instead of calling Gemini.

## Status

Scaffold only — no implementation yet. `src/` and `tests/` are placeholders (each holds a `.gitkeep`).
Implementation lands per `PYTHON-PHP-REPLICATION-PLAN.md`'s execution phases (see the plan's §8 table for
this chapter's phase and gating dependencies).

## Run offline

```bash
uv run python examples/ch01-landscape/eco-pharma-redesigner/src/main.py     # pending implementation
```

Offline runs use the deterministic fallback described in the repo root README — no API key required.

## Run live

```bash
cp examples/ch01-landscape/eco-pharma-redesigner/.env.example examples/ch01-landscape/eco-pharma-redesigner/.env
# edit examples/ch01-landscape/eco-pharma-redesigner/.env with real keys
uv run python examples/ch01-landscape/eco-pharma-redesigner/src/main.py     # pending implementation
```

## Test

```bash
uv run pytest examples/ch01-landscape/eco-pharma-redesigner                 # pending implementation; offline + keyless by default
uv run pytest examples/ch01-landscape/eco-pharma-redesigner -m live         # live suite, requires real keys in .env
```

## Environment variables

- `GOOGLE_API_KEY` — Gemini vision. Offline mode (canned fixture) runs without it.
- `GEMINI_MODEL` — Overrides the default Gemini model.
