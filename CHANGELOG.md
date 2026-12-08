# Changelog

All notable changes to this repository are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). The tag `v1.0.0-print` (21 Oct 2026)
marks the print baseline.

## [1.0.2] - 2026-12-08

Erratum release: `main` is fast-forwarded to this state and tagged `v1.0.2`.

### Fixed

- ch01 `enterprise-risk-auditor`: the live fetch of the vendor's security page calls Firecrawl's v2
  API (`POST https://api.firecrawl.dev/v2/scrape`). Firecrawl's v1 API ends on 10 December 2026
  (HTTP 410 afterwards); a call to it would fail and the example would continue on its offline
  fixture. The request and the reply are the same on v2. Code, one test, `.env.example` and the
  example's documents changed; no dependency moved.

## [1.0.1] - 2026-12-06

Erratum release: `main` is fast-forwarded to this state and tagged `v1.0.1`.

### Changed

- OpenRouter model defaults are now OpenRouter's rolling aliases, which always point to the newest
  model of a family, because OpenRouter stopped serving `google/gemini-2.5-flash` and
  `google/gemini-2.5-pro` in December 2026 and live mode failed for a reader who set only a key:
  `google/gemini-2.5-flash` to `~google/gemini-flash-latest`, `google/gemini-2.5-pro` to
  `~google/gemini-pro-latest`, `google/gemini-2.5-flash-lite` and `anthropic/claude-haiku-4.5` to
  `~anthropic/claude-haiku-latest`, `openai/gpt-4o-mini` to `~openai/gpt-mini-latest`. Direct-provider
  ids (no provider prefix) are unchanged. Set the model variable to pin a specific model.
- ch03 `patterns-sampler`: the model call asks for up to 4096 reply tokens (was 1024). A reasoning
  model can spend the smaller budget on thinking alone and return an empty reply.
- Dependabot now proposes same-major updates once a quarter (was weekly). The offline suite still
  runs every Monday on `updates`.
- In that scheduled run the dependency audit reports a new advisory as a warning and opens no issue;
  on every push and pull request the audit still fails the job.

## [1.0.0] - 2026-12-01

First public release. Changes since `v1.0.0-print`:

### Security

- `opentelemetry-sdk` and `opentelemetry-exporter-otlp-proto-http` 1.45.1 to 1.45.2 (the
  OpenTelemetry family 0.66b1 to 0.66b2 follows); `pyasn1` 0.6.4 to 0.6.5, to clear known
  advisories. `pip-audit` reports no known vulnerabilities.

### Added

- Dependabot configuration: one weekly grouped pull request per ecosystem (`uv`, GitHub Actions)
  against `updates`.
- `weekly.yml`: starts the CI workflow on `updates` every Monday; a failed run opens an issue and a
  green run closes it.
- `CITATION.cff` and this changelog.
- `llms.txt`, `SECURITY.md` and `CONTRIBUTING.md`.
- Ports of missing TypeScript test cases for chapters 3 and 10, and the per-request Gemini timeout
  (`GEMINI_TIMEOUT_MS`) for chapter 17.

### Changed

- Package version 0.1.0 to 1.0.0; project URLs added to `pyproject.toml`.
- Every dependency is pinned exactly to the version `uv.lock` resolves; the unused direct
  `langchain-core` dependency is dropped.
- CI pins uv 0.11.19 and `pip-audit` 2.10.1, runs on `updates` as well as `main`, runs the
  `personal-agent` tests without the `telegram` extra, and pins its actions by commit SHA.
- Chapter 7: one scripted fallback per proposer run, so a failing live call still converges.
- Branch policy: `main` is the released state (tag `v1.0.0`) and is locked; it moves only by a
  fast-forward from `updates`.
- The book link is https://agenticaiarchitectures.com.
- Documentation audit fixes: counts, stacks, commands and the book byline.

### Licence

- The `AgenticMedicalImagingHelper` README now says that the TypeScript original is GPL v3 and that
  this Python port is relicensed MIT by the sole copyright holder.
