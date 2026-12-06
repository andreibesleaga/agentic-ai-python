# Contributing

Thanks for reading the book and looking at the code. This repository is the Python translation
of the book's TypeScript companion code, and one constraint shapes everything below: **the `main`
branch is the released state and is locked.**

## The two branches

| Branch | Purpose | Accepting changes? |
| ------ | ------- | ------------------ |
| `main` | The released state (the newest `v1.x` tag; first release `v1.0.0`, 1 Dec 2026): `updates` is fast-forwarded into it when an erratum is released. Tag `v1.0.0-print` marks the 21 Oct 2026 print baseline. | No. |
| `updates` | Later fixes, documentation corrections and dependency upgrades. | Yes. **Send pull requests here.** |

The printed listings are TypeScript and live in
[`agentic-ai-architectures`](https://github.com/andreibesleaga/agentic-ai-architectures). If you
have found an error in a printed listing, please open an issue there — those are tracked as book
errata. If this Python port behaves differently from the TypeScript original in a way that
[KNOWN-DIFFERENCES.md](./KNOWN-DIFFERENCES.md) and the example's README do not explain, open an
issue here.

## Reporting an issue

Issues are welcome, especially:

- An example that behaves differently from its TypeScript original without a documented reason.
- A `README.md`, `docs/PRODUCT.md` or `llms.txt` claim that is not true of the code (wrong test
  counts, wrong commands, wrong architecture description).
- An example that fails to run from a clean clone by following its README.

Please say which **branch** and which **project folder**, paste the exact command and its output,
and include your Python and uv versions. For security reports, follow [SECURITY.md](./SECURITY.md)
instead of opening a public issue.

## Running things locally

There is one root-level dependency set, locked in `uv.lock`. From the repository root:

```bash
uv sync --frozen --all-extras --dev                          # install exactly what uv.lock pins
uv run ruff check .                                          # lint
uv run pytest examples/<ch>/<example>/tests -q               # one example's offline suite
./scripts/smoke.sh                                           # every entry point, keyless
```

Run pytest **one example at a time**: examples are import-isolated, so top-level module names
(`llm.py`, `trace.py`, …) repeat across them and clash in a single process. Each example's
`README.md` lists its exact commands, and the toolchain baseline is in the root
[README](./README.md).

CI runs the same commands; see [README › Verified toolchain](./README.md#verified-toolchain). Every
quarter Dependabot proposes same-major updates (one grouped pull request against `updates` per
ecosystem; releases at least 7 days old). The full offline suite still runs every Monday on `updates`,
and a failing run opens an issue; in that scheduled run a new advisory is reported as a warning and is
cleared at the next quarterly update, while on every push and pull request the audit must pass. Live
suites (`tests/live/`, the `live` marker) are not run in CI; run them locally with real keys in a
local `.env`, as each example's README describes.

## What a good change looks like

- **Every default test suite runs offline and keyless.** An API key must always be optional, with
  a deterministic fallback behind the same seam. If a test needs the network, mark it `live` and
  put it under `tests/live/`; the root `addopts` deselects it by default.
- **No wall-clock or timing-dependent assertions.** Inject a fixed clock instead, and do not call
  `sleep()` in tests.
- **The lockfile is the reproducible surface.** Change dependencies in `pyproject.toml`, run
  `uv lock`, and commit `uv.lock` in the same change; CI's `--locked` install fails if the two
  drift.
- **Docs must stay true.** If you change a test count, a command, a file layout or an architecture
  decision, update that example's `README.md`, its `docs/PRODUCT.md`, its `llms.txt` and the
  counts in [examples/README.md](./examples/README.md) in the same change.
- **Keep it small and readable.** These examples are teaching artefacts; the clearest version that
  demonstrates the pattern beats the most complete one.
- Run `ruff`, the suite of every example you touched and `./scripts/smoke.sh` before opening the
  PR, and say in the PR what you ran and what you saw.

## Licence

Contributions are accepted under the repository's licence: MIT (see [LICENSE](./LICENSE)).
