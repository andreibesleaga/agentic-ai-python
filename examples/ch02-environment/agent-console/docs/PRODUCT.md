# Agent Console (Python) — Product Design

> Companion document for **Chapter 2** of *Agentic AI Architectures: Multi-Agent System Patterns
> with TypeScript*, Python replica. Port of the TypeScript original's
> [`docs/PRODUCT.md`](https://github.com/andreibesleaga/agentic-ai-architectures/blob/main/examples/ch02-environment/docs/PRODUCT.md).
> The product here is a *practitioner environment check* rather than an agent.

## 1. Summary

The TypeScript original is a whole pnpm + Turborepo monorepo — a Dev Container, a
docker-compose Ollama service, a Continue IDE config, shell scripts for bootstrap /
prereqs / model-pull, and one sample app (`apps/agent-console`) that proves the workspace
builds and tests. This Python port keeps only the part of that monorepo a reader actually
runs and tests: a single **stdlib-only environment-readiness CLI**, `src/main.py`, built on
one pure module, `src/environment_report.py`. There is no workspace to scaffold — `uv` and
`pyproject.toml` already are the Python equivalent of pnpm + Turborepo's task graph — so this
example's whole job is answering "is this machine ready for the rest of the book's Python
examples?"

## 2. PRD — Product Requirements

- **Audience.** Every reader of the book setting up a local Python environment before running
  the examples from Chapter 4 onward.
- **Problem.** The TS chapter's problem — local environments diverge enough to turn a sound
  design into a fragile workflow — has a much smaller Python surface: no compiled toolchain, no
  container, no workspace protocol. What's left to check is the interpreter version, `uv`
  presence, the handful of env vars later chapters read, and (optionally) whether a local
  Ollama daemon answers, for readers who want the same local-first model loop the TS chapter
  documents.
- **Goals.** (a) one command reports readiness (`uv run python .../src/main.py`); (b) the
  report never fails the run — missing optional pieces are just data; (c) the same local-model
  defaults (`qwen2.5-coder:7b` / `qwen2.5-coder:1.5b`, Ollama on `:11434`) as the TS workspace,
  for continuity across languages.
- **Non-goals.** Reproducing the Dev Container, Turborepo task graph, or Continue IDE config in
  Python — none of those have a meaningful Python analogue (see README's
  *Simplifications vs the TypeScript version*).
- **Acceptance criteria.** (a) `uv run python examples/ch02-environment/agent-console/src/main.py`
  exits 0 on a clean machine with no env vars and no network; (b) `uv run pytest
  examples/ch02-environment/agent-console/tests -q` passes keyless and offline; (c) the report
  never crashes regardless of which optional pieces (uv, Ollama, API keys) are absent.

## 3. SPEC — Functional & Non-Functional

**Functional**

- `src/environment_report.py`: pure `create_environment_report(env, python_version, which,
  probe, probe_timeout) -> EnvironmentReport` plus `render_environment_report(report) -> str`.
  Checks, in order: `python-version` (floor 3.11), `uv` (toolchain binary presence via an
  injected `which`), the three config env vars with defaults (`OLLAMA_HOST`,
  `DEFAULT_CHAT_MODEL`, `DEFAULT_AUTOCOMPLETE_MODEL` — always resolvable, so status is always
  `OK`, only the detail differs), the two optional secrets (`OPENAI_API_KEY`,
  `OPENROUTER_API_KEY` — `MISSING` is a normal, non-fatal result, and the value itself is never
  echoed), and one `ollama-connectivity` probe (`SKIPPED` when no probe is supplied, `OK` /
  `UNREACHABLE` otherwise, never raising).
- `src/main.py`: wires the real `os.environ`, `sys.version_info`, `shutil.which`, and a
  `urllib.request`-based Ollama probe (`GET {host}/api/tags`, short timeout, any exception ->
  unreachable) into `create_environment_report`, prints `render_environment_report`, and always
  returns exit code 0.

**Non-functional**

- Zero new dependencies — Python stdlib only (`os`, `shutil`, `sys`, `urllib.request`,
  `dataclasses`, `enum`), matching the TS app's own dependency-free `src/`.
- Deterministic: every check is a pure function of injected inputs; `tests/` never touches the
  real environment, filesystem toolchain, or network.
- The probe has a short (0.5s) timeout so the CLI stays snappy when nothing is listening on
  `:11434`.

**Out-of-scope**

- Container/workspace/IDE tooling — see README.

## 4. User Stories

1. *As a reader, I want to know in one command whether my Python setup matches what the book
   expects, so that I don't debug a later chapter's failure that was actually an environment gap.*
   - Given a fresh clone, when I run `uv run python examples/ch02-environment/agent-console/src/main.py`,
     I see my Python version, whether `uv` is on `PATH`, which optional API keys are set, and
     whether a local Ollama daemon answers — and the command exits 0 either way.
2. *As a reader who wants the same local-first model loop as the TS chapter, I want the report
   to tell me if Ollama isn't reachable yet, so that I know to start it before relying on it.*
   - Given no Ollama daemon running, the `ollama-connectivity` line reads `UNREACHABLE` — not a
     crash, not a silent hang.
3. *As a test author, I want the report logic testable without touching the real machine, so
   that CI is deterministic.*
   - Given injected `env`, `which`, and `probe` callables, `create_environment_report` returns
     the same `EnvironmentReport` every time, independent of what's actually installed.

## 5. Architecture

A single pure-function seam, no diagrams needed at this scale:

```
main.py  --(os.environ, sys.version_info, shutil.which, probe_ollama)-->  environment_report.py
                                                                                    |
                                                                         EnvironmentReport (checks: list[CheckResult])
                                                                                    |
                                                                          render_environment_report()
                                                                                    |
                                                                                 stdout
```

The TS original's `docs/{context,runtime,components}.png` diagram a pnpm/Turborepo/Docker
monorepo that this port intentionally does not reproduce (see README); they are not carried
over here since they would describe infrastructure this example doesn't have.

## 6. Implementation Map

| Chapter primitive (§) | TypeScript implementation | Python implementation |
|------------------------|-----------------------------|--------------------------|
| Local-first environment (§2.3) | `docker-compose.yml` (Ollama) + Continue YAML | `probe_ollama()` in `src/main.py` (reachability only; no container to launch from Python) |
| Toolchain / version floor (§2.5, `scripts/check-prereqs.sh`) | Node major version, `pnpm --version`, `docker info` checks in shell | `python-version` + `uv` checks in `environment_report.py` |
| Workspace + task graph (§2.5) | `pnpm-workspace.yaml` + `turbo.json` | `pyproject.toml` + `uv` (repo-root, not reproduced per example) |
| Dev container (§2.6) | `.devcontainer/devcontainer.json` (Node 24-bookworm) | none — documented as a simplification |
| Optional inference tools (§2.4) | `scripts/pull-models.sh` | none — documented as a simplification; readers use the TS scripts or `ollama pull` directly |

## 7. Summary

Same substrate role as the TS chapter, sized to what Python actually needs: there is no
compiled build step, no npm-style workspace protocol, and `uv`/`pyproject.toml` already give
every later chapter a shared dependency graph. What's left worth checking on a fresh machine —
interpreter version, toolchain presence, the env vars later chapters read, and whether a local
model server answers — is exactly what `agent-console` reports.

## 8. References

- Manuscript: Ch2 entire — §2.2 (hardware), §2.3 (local-first), §2.4 (inference), §2.5
  (workspace), §2.6 (dev container).
- Code: `src/environment_report.py`, `src/main.py`.
- TypeScript original: `agentic-ai-architectures/examples/ch02-environment/` (see its own
  `docs/PRODUCT.md` for the full monorepo product design this port simplifies).
- Cross-chapter: every Python example from ch04 onward assumes the repo-root `pyproject.toml`
  / `uv` toolchain this example reports on.
