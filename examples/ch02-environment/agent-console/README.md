# Agent Console

Chapter 2 — [`Setting Up the Practitioner's Environment`](../../ch02-environment/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch02-environment/apps/agent-console`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch02-environment/apps/agent-console).

Stack: **Python stdlib only** — no new dependencies.

## Product design

See [`docs/PRODUCT.md`](./docs/PRODUCT.md) for the product design map.

## What it demonstrates

A stdlib-only environment-readiness CLI. Running it prints a report with, in order:

1. **`python-version`** — is the interpreter at or above the 3.11 floor?
2. **`uv`** — is the `uv` toolchain binary on `PATH`?
3. **Config env vars** (`OLLAMA_HOST`, `DEFAULT_CHAT_MODEL`, `DEFAULT_AUTOCOMPLETE_MODEL`) —
   each has a sane default (mirroring the TS workspace's local-model defaults), so these are
   always reported `OK`; the detail shows whether the machine overrode the default.
4. **Optional secrets** (`OPENAI_API_KEY`, `OPENROUTER_API_KEY`) — presence is reported, the
   value is never echoed; `MISSING` is expected and non-fatal on a keyless machine.
5. **`ollama-connectivity`** — a short-timeout (0.5s) probe against a local Ollama daemon's
   `/api/tags` endpoint. `UNREACHABLE` (no daemon running) never fails the report.

The report **always exits 0**. This is a diagnostic tool, not a gate — every example in this
repo already has a deterministic offline fallback, so nothing here needs to block a reader who
hasn't installed Ollama or set an API key.

## Run offline

```bash
uv run python examples/ch02-environment/agent-console/src/main.py
```

No environment variables or network access are required — this is the default. Prints the
report and exits `0`, even with everything missing.

## Run live (env vars)

Nothing here calls a hosted LLM, so "live" only changes what the report shows — set real values
to see `OK` instead of `MISSING`/`UNREACHABLE`:

```bash
cp examples/ch02-environment/agent-console/.env.example examples/ch02-environment/agent-console/.env
# edit .env: set OPENAI_API_KEY / OPENROUTER_API_KEY, or point OLLAMA_HOST at a running daemon
export $(grep -v '^#' examples/ch02-environment/agent-console/.env | xargs)
uv run python examples/ch02-environment/agent-console/src/main.py
```

To see the `ollama-connectivity` check report `OK`, start Ollama first (native install or the
TypeScript workspace's `docker compose up -d ollama`), then rerun.

## Test

```bash
uv run pytest examples/ch02-environment/agent-console/tests -q
```

Fully offline and keyless — every check function takes its environment, interpreter version,
`which` lookup, and connectivity probe as injected parameters (see `tests/test_environment_report.py`
and `tests/test_main.py`), so the suite never depends on what's actually installed on the
machine running it, and never opens a real socket.

## Simplifications vs the TypeScript version

- **The whole pnpm + Turborepo monorepo collapses to one script.** The TS original is a
  workspace (`package.json` + `pnpm-workspace.yaml` + `turbo.json`) with a `.devcontainer/`,
  `docker-compose.yml` (Ollama), `.continue/config.yaml`, `agents/AGENTS.md`, and
  `scripts/{bootstrap,check-prereqs,pull-models}.sh`. Python already gets an equivalent
  workspace/task-graph story for free from the repo-root `pyproject.toml` + `uv`, so none of
  that machinery is reproduced per example — only the one thing a reader actually *runs*, the
  `apps/agent-console` smoke app, is ported.
- **`scripts/check-prereqs.sh`'s shell checks (git/docker/node/pnpm presence, Node major
  version, `docker info`) become `python-version` + `uv` checks** in
  `src/environment_report.py` — the Python-toolchain equivalents of what a reader needs before
  the rest of the book's Python examples will run.
- **No Dev Container, Continue IDE config, or Docker Compose Ollama service are reproduced.**
  They are language-neutral config, already fully documented in the TypeScript original; a
  Python reader who wants the same reproducible-editor or containerised-Ollama setup uses the
  TS workspace's files directly. `docker-compose.yml`'s Ollama service and `.continue/config.yaml`'s
  model choices are why this port keeps the exact same default model names
  (`qwen2.5-coder:7b` / `qwen2.5-coder:1.5b`) and Ollama port (`11434`).
- **`environment-report.ts`'s `packageManager` / `workspaceLayout` fields have no Python
  analogue** and are dropped — there is no `pnpm-workspace.yaml` equivalent per example. In
  their place, this port adds the `python-version`, `uv`, and env-var/connectivity **checks**
  the TS version didn't have (it only *rendered* already-resolved values; it didn't check
  anything) — see the plan spec's "env-check CLI" framing for why.
- **The optional connectivity probe is new relative to the TS `environment-report.ts`** (which
  never made a network call) but mirrors what `scripts/pull-models.sh` assumes is already true
  (an Ollama daemon answering on `:11434`) — made explicit and testable here via an injectable
  `probe` callable, always with a short timeout, never failing the run.
- **`agents/AGENTS.md`** (machine-readable repo conventions for coding agents) has no
  chapter-specific Python analogue — the *Conventions* section of this repo's root `README.md`
  plays that role at the whole-repo level instead of per example.

## Environment variables

| Variable | Required | Effect when unset |
| -------- | :------: | ------------------ |
| `OLLAMA_HOST` | No | Defaults to `http://127.0.0.1:11434` (used for the connectivity probe) |
| `DEFAULT_CHAT_MODEL` | No | Defaults to `qwen2.5-coder:7b` |
| `DEFAULT_AUTOCOMPLETE_MODEL` | No | Defaults to `qwen2.5-coder:1.5b` |
| `OPENAI_API_KEY` | No | Reported `MISSING`; offline fallback used elsewhere in this repo |
| `OPENROUTER_API_KEY` | No | Reported `MISSING`; offline fallback used elsewhere in this repo |

## License

MIT — see [LICENSE](../../../LICENSE).
