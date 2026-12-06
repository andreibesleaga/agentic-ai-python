# Security Policy

This repository is the **Python translation of the companion code for a book**. Every project
here exists to teach an architectural pattern in the smallest readable form. Several examples
deliberately demonstrate insecure or unhardened behaviour so the book can discuss it. Please read
the next section before reporting anything.

## Intentionally unhardened by design

These are teaching artefacts, not defects. The `LocalSandbox` warning is also in that example's
`README.md` and in [KNOWN-DIFFERENCES.md](./KNOWN-DIFFERENCES.md):

- **`ch16-future-scalable-evolving/hybrid-agent` — `LocalSandbox`.** It runs model-generated
  commands through the host shell, as the user who started the process, with **no isolation**:
  only the working directory (a throwaway temp dir) and a wall-clock timeout change. It is the only
  sandbox in this port; the Kubernetes tier of the TypeScript original is not ported. Never point
  `LocalSandbox` at untrusted input.
- **`ch11-a2a-protocol/concierge-vendor` — the `dev-token` bearer token.** The offline default
  token is a fixed, public string so both halves of the demo agree without setup. It protects
  nothing; set your own `VENDOR_BEARER_TOKEN` for anything beyond the demo.
- **Guardrail demos are illustrative.** The heuristic firewall, the PII detector and the YAML
  policy engine in `ch15-governance/compliance-proxy`, and the validators elsewhere, are
  teaching-scale implementations. They are not a substitute for a reviewed security product.

## Supported versions

| Branch | What it is | Security updates |
| ------ | ---------- | ---------------- |
| `main` | The released state (the newest `v1.x` tag; first release `v1.0.0`, 1 Dec 2026), locked; `updates` is fast-forwarded into it when an erratum is released (tag `v1.0.0-print` marks the 21 Oct 2026 print baseline). | No; fixes land on `updates`. |
| `updates` | Later fixes and dependency upgrades. | Yes — this is where security fixes land. |

The dependency set is pinned in `uv.lock`. CI audits that locked set with `pip-audit` on every
push and pull request and every Monday on `updates`, and fails on any known vulnerability on a push or
pull request (see the root [README](./README.md)); in the scheduled Monday run a new advisory is
reported as a warning and is cleared at the next quarterly update. Dependabot proposes same-major
updates once a quarter in a grouped pull request against `updates`, and a failed weekly run opens an issue. If you are evaluating the dependency posture, look at `updates` first.

## Reporting a vulnerability

Please report privately through GitHub, not in a public issue:

**Security → Advisories → Report a vulnerability** on this repository
(<https://github.com/andreibesleaga/agentic-ai-python/security/advisories/new>).

Include the project folder, the branch, the commands to reproduce, and what an attacker gains. You
should get an acknowledgement within about a week; this is a book companion maintained by one
author, so please allow reasonable time.

### In scope

- Anything that lets example code harm a reader who follows the documented steps.
- Committed secrets or credentials (none should exist; the only `.env` files tracked are
  `.env.example` templates containing placeholders).
- A security-relevant claim in a `README.md` or `docs/PRODUCT.md` that is untrue of the code — a
  reader trusting a wrong claim is a real problem.

### Out of scope

- The intentionally unhardened items listed above.
- Advisories in locked transitive dependencies that are not reachable from a documented code path.
- Findings that require already having code execution on the reader's machine.

## Using these examples

Treat every project as a starting point for learning, not as production-ready code. Before
adapting anything here: supply your own secrets management, review the trust boundary of any
sandbox or tool-calling surface, and re-resolve dependencies against current versions rather than
the locked ones.
