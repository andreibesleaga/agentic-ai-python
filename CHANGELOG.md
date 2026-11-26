# Changelog

All notable changes to this repository are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). The tag `v1.0.0-print` (21 Oct 2026)
marks the print baseline.

## [1.0.0] - 2026-12-02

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
