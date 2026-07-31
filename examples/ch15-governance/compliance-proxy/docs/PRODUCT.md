# Compliance Proxy — Product Design

> Companion design summary for **Chapter 15** of *Agentic AI Architectures: Multi-Agent System Patterns with TypeScript*. This is the Python replica of the TypeScript example's design doc: same product, same architecture, Python stack. Self-contained — the book chapter carries the teaching, the code carries the detail.

## 1. Summary

A standalone FastAPI + uvicorn reverse proxy that sits between AI agents and LLM providers, enforcing governance policies at the network layer. Six guard stages — JWT auth → sliding-window circuit breaker → semantic firewall → YAML policy engine → upstream forwarding → append-only hash-chained audit log. Hexagonal architecture (`src/{adapters, application, domain, infrastructure}`). If a request fails any gate, the proxy returns 403/503 locally and the upstream call is never opened.

## 2. Product requirements

- **Audience.** Platform / security teams operating multiple agents that talk to LLM providers and need centralised policy enforcement.
- **Problem.** Per-agent governance is unauditable and inconsistent; a network-layer policy boundary unifies enforcement, logging, and incident response across every agent.
- **Goals.** (a) policy enforcement as a proxy hop, not a library; (b) YAML-driven role / model / tool / PII / encryption rules; (c) tamper-evident audit; (d) OWASP LLM-Top-10 coverage (LLM01 / 02 / 06 / 10).
- **Non-goals.** Replacing the agent's own guardrails; SLO-grade availability beyond the breaker; full proxy feature parity with NGINX; TLS termination (a reverse proxy does that).
- **Acceptance criteria.** Every guard rejects locally before the upstream socket opens; the audit log is hash-chain-verifiable; `policies.yml` is loaded once at startup, so editing it requires a restart; the full suite passes offline with no API key (`uv run pytest examples/ch15-governance/compliance-proxy/tests -q`).

## 3. Surfaces

- HTTP entry on port 8080 (`adapters/server.py`): `GET /health`, `POST /v1/chat/completions`.
- Six-stage guard pipeline (`application/request_pipeline.py`).
- YAML policy engine (`infrastructure/yaml_policy_engine.py`) loading `policies.yml` — model allowlist, per-role token limits, tool restrictions, PII blocking, encryption posture.
- Append-only JSONL audit log with a SHA-256 hash chain (`infrastructure/file_audit_logger.py`), created `0600`.
- Configuration + the request/response contract: see the **Run live** table in [`../README.md`](../README.md).

## 4. User Stories

1. *As a platform owner, I want one policy file for all agents so that I don't ship policy in every agent's code.*
   - Given an edited `policies.yml`, when the proxy is restarted, every subsequent request is gated against the new rules. (Policy is read once by `load_policy_file`; there is no hot reload.)

2. *As a security engineer, I want PII to never leave the perimeter so that prompt injection can't exfiltrate secrets.*
   - Given a request body containing an SSN, when the firewall + policy engine run, the request returns 403 with a `PII detected: [...]` violation and never reaches the upstream.

3. *As an auditor, I want a tamper-evident log so that I can prove what happened during an incident window.*
   - Given any request (allowed or blocked), when the audit logger appends, the new entry's `previousHash` matches the prior entry's `entryHash`, and rehashing any line reproduces its `entryHash`.

4. *As an SRE, I want failure cascades contained so that a flaky upstream doesn't burn token budget.*
   - Given the sliding-window breaker fires, when subsequent requests arrive inside the window, they return 503 locally and the upstream is not opened.

## 5. Architecture

**Context.**

![Context](context.png)

**Runtime — six-stage pipeline.**

![Runtime](runtime.png)

**Components — hexagonal layers.**

![Components](components.png)

Dependency rule, enforced by hand and visible in the imports: `domain` imports nothing outward and performs no I/O, reads no clock and reads no environment; `application` imports only `domain`; `infrastructure` implements the `domain` ports; `adapters` is the FastAPI shell; `main.py` is the only module that reads `os.environ`. Every effect — clock, policy file, audit path, HTTP client — is injected at construction, which is exactly what makes the offline, keyless, socket-free test suite possible.

## 6. Implementation Map

| Chapter primitive (§) | Implementation |
|------------------------|-----------------|
| Six-stage pipeline (§15.3) | `src/application/request_pipeline.py` |
| YAML policy engine (§15.4) | `src/infrastructure/yaml_policy_engine.py` + `policies.yml` |
| Semantic firewall (§15.5, OWASP LLM01) | `src/infrastructure/heuristic_firewall.py` |
| Sliding-window breaker (§15.5, OWASP LLM10) | `src/infrastructure/sliding_window_breaker.py` |
| Hash-chained audit (§15.6) | `src/infrastructure/file_audit_logger.py` |
| Encryption posture (§15.7) | `src/infrastructure/encryption_policy_validator.py` |
| Role-based access (§15.4, OWASP LLM06) | `roles:` section of `policies.yml` |

## 7. Why it matters

The proxy is the **network-layer governance pattern** the rest of the book references whenever a chapter mentions "external policy enforcement" — Ch14's observable-agent and Ch16's hybrid-agent can both plug it in as a sidecar with zero code changes. The hexagonal layering keeps the policy engine, firewall, breaker and audit logger independently substitutable: the Python port swapped the entire adapter ring (Fastify → FastAPI, `fetch` → `httpx`, zod → pydantic) without touching a line of policy logic, which is the clearest possible demonstration that the boundary is real.

## 8. References

- Manuscript: Ch15 (§15.3 pipeline, §15.4 policy, §15.5 firewall + breaker, §15.6 audit, §15.7 encryption posture).
- Code: `src/{adapters,application,domain,infrastructure}/`; `tests/`; `policies.yml`.
- External: FastAPI, uvicorn, pydantic v2, PyJWT, PyYAML, httpx.
- TypeScript original: `agentic-ai-architectures/examples/ch15-governance/compliance-proxy` (Fastify 5, Zod 3, js-yaml, uuid).
- Cross-chapter: Ch14 (sidecar with observable-agent), Ch16 (hybrid-agent sidecar), Ch17 (regulated-software framing).
