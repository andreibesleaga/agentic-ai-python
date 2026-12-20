# Compliance Proxy

Chapter 15 — [`Security, Governance & Compliance`](../../ch15-governance/) · Python replica of the TypeScript original at
[`agentic-ai-architectures/examples/ch15-governance/compliance-proxy`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch15-governance/compliance-proxy).

A reverse proxy that sits between AI agents and LLM providers and enforces governance at the
network layer. If a request fails any gate, the proxy answers `403`/`503` locally and the
upstream call is never opened.

```
Agent ─▶ localhost:8080 ─▶ [JWT → Circuit Breaker → Firewall → Policy → Proxy → Audit] ─▶ api.openai.com
```

Stack: **fastapi · uvicorn · pyjwt · pyyaml · httpx** — all already in the repo root
`pyproject.toml`; this example adds no dependency.

## Product design

See [`docs/PRODUCT.md`](./docs/PRODUCT.md) for the product view; diagrams in `docs/`.

![Context](./docs/context.png)

![Components](./docs/components.png)

## What it demonstrates

Six guard stages, in this order:

| # | Stage | Where | Refuses with |
| - | ----- | ----- | ------------ |
| 1 | JWT auth (ephemeral identity, scoped claims) | `adapters/server.py` | `401` |
| 2 | Per-agent rate limit + 1 MB body cap | `adapters/server.py`, `adapters/rate_limiter.py` | `429` / `413` |
| 3 | Sliding-window circuit breaker | `infrastructure/sliding_window_breaker.py` | `503` |
| 4 | Semantic firewall (prompt injection + blocked patterns) | `infrastructure/heuristic_firewall.py` | `403` |
| 5 | YAML policy engine (models · tokens · tools · PII) | `infrastructure/yaml_policy_engine.py` | `403` |
| 6 | Upstream forward + EU AI Act transparency headers | `adapters/proxy_handler.py` | `502` on a bad upstream |

Every outcome, allowed or blocked, is appended to a hash-chained JSONL audit log
(`infrastructure/file_audit_logger.py`) created with `0600` permissions.

The **architecture is the teaching point**: `domain/` holds data contracts and four `Protocol`
ports and imports nothing outward — no I/O, no clock, no environment. `application/` orchestrates
those ports. `infrastructure/` implements them. `adapters/` is the FastAPI shell. Dependencies
point inward only; the clock, the policy file, the audit path and the HTTP client are all injected,
which is why the whole suite runs with fixed clocks, no sockets and no keys.

```
src/
├── main.py                                   # composition root: the only module that reads env
├── config.py                                 # pydantic-validated env config (was zod)
├── domain/                                   # types + 4 ports; imports nothing outward
│   ├── types.py  policy_engine.py  circuit_breaker.py  audit_logger.py  semantic_firewall.py
├── application/request_pipeline.py           # the guard chain
├── infrastructure/                           # pii_detector · sliding_window_breaker ·
│                                             # yaml_policy_engine · heuristic_firewall ·
│                                             # file_audit_logger · encryption_policy_validator
└── adapters/                                 # server.py · proxy_handler.py · rate_limiter.py
policies.yml                                  # the rules — byte-identical to the TypeScript file
scripts/generate_token.py                     # mint a test agent JWT
tests/                                        # 9 unit suites + 1 integration suite + live/
```

## Run offline

No environment variables, no key, no network:

```bash
uv run python examples/ch15-governance/compliance-proxy/src/main.py
```

It builds the whole stack, prints the resolved config and the encryption-posture findings, then
pushes three representative requests through the guard chain and exits `0`:

```
clean request        forwarded 200
PII in the prompt      blocked 403  Policy violation: PII detected: [email]
prompt injection       blocked 403  Blocked by semantic firewall: matched injection pattern "..."
```

The offline run writes its audit log to the system temp directory, never into the repo.

## Run live (env vars)

```bash
cp examples/ch15-governance/compliance-proxy/.env.example examples/ch15-governance/compliance-proxy/.env
$EDITOR examples/ch15-governance/compliance-proxy/.env   # UPSTREAM_API_KEY + JWT_SECRET

set -a; . examples/ch15-governance/compliance-proxy/.env; set +a
uv run python examples/ch15-governance/compliance-proxy/src/main.py --serve
uv run python examples/ch15-governance/compliance-proxy/scripts/generate_token.py

curl -X POST http://localhost:8080/v1/chat/completions \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"model":"gpt-4o","messages":[{"role":"user","content":"Hello"}]}'
```

`--serve` refuses to start without `UPSTREAM_API_KEY` and `JWT_SECRET` (exit `1`) — the offline
placeholders are never used to serve real traffic.

| Variable | Required | Default | Description |
| -------- | -------- | ------- | ----------- |
| `UPSTREAM_API_KEY` | for `--serve` | — | Real upstream API key; the agent never sees it |
| `JWT_SECRET` | for `--serve` | — | Signs/verifies agent tokens (use ≥ 32 chars) |
| `PORT` | No | `8080` | Listen port |
| `UPSTREAM_URL` | No | `https://api.openai.com` | Root or `/v1` base both accepted |
| `POLICY_FILE` | No | `policies.yml` beside `src/` | YAML policy file |
| `AUDIT_LOG_FILE` | No | `audit.jsonl` beside `src/` | Audit log path (created `0600`) |
| `AGENT_TLS_TERMINATED` | No | `false` | Attest ingress is HTTPS / mTLS |
| `AUDIT_LOG_ENCRYPTED_AT_REST` | No | `false` | Attest the audit log is on encrypted storage |
| `TLS_KEY_FILE` / `TLS_CERT_FILE` | No | — | Optional native HTTPS listener (set both) |
| `CIRCUIT_BREAKER_THRESHOLD` | No | `10` | Failures that trip the breaker |
| `CIRCUIT_BREAKER_WINDOW_MS` | No | `60000` | Breaker window |
| `RATE_LIMIT_MAX` / `RATE_LIMIT_WINDOW_MS` | No | `60` / `60000` | Per-agent rate limit |
| `UPSTREAM_MODEL` | No | `gpt-4o-mini` | Model the live smoke tests request (`tests/live/test_smoke.py`) |

## Test

```bash
# offline, deterministic, keyless — this is what CI runs
uv run pytest examples/ch15-governance/compliance-proxy/tests -q

# live smoke: two real requests through the proxy (one forwarded, one blocked)
UPSTREAM_API_KEY=sk-... uv run pytest -m live \
    examples/ch15-governance/compliance-proxy/tests/live -q
```

121 offline tests: nine unit suites ported case-for-case from the TypeScript originals, plus an
integration suite that drives the real FastAPI app through `TestClient` against an in-process stub
upstream (`httpx.MockTransport`). No port is bound, nothing sleeps, every clock is a fake, and
every audit log lands in `tmp_path`.

## How it maps to Chapter 15

| Concept | Implementation |
| ------- | -------------- |
| Ephemeral identity | JWT tokens with scoped claims |
| Network-layer policy-as-code | `policies.yml` + `yaml_policy_engine.py` |
| EU AI Act transparency | `X-AI-Provider`, `X-AI-Model`, `X-AI-Generated` headers |
| EU AI Act audit trail (Art. 12) | Append-only JSONL + SHA-256 hash chain |
| Prompt-injection defence (OWASP LLM01) | `heuristic_firewall.py` |
| Excessive-agency prevention (OWASP LLM06) | Role-based tool + model restrictions |
| Agentic Drift brake | Local `403`/`503` before any upstream call |
| Encryption controls | HTTPS upstream + ingress + at-rest attestation |

The hash chain is unkeyed: it shows edits only if the latest hash is also stored somewhere else; it supports, but does not by itself meet, Article 12 record-keeping.

## Simplifications vs the TypeScript version

- **Adapter swap only.** Fastify → FastAPI/uvicorn, `@fastify/jwt` → `pyjwt`, `fetch` →
  `httpx.AsyncClient`, `js-yaml` → `pyyaml`, zod → pydantic. The domain, application and
  infrastructure layers are a ~1:1 port, with the original layer names and boundaries.
- **No native HTTPS listener test.** TLS terminates at a reverse proxy or service mesh in front of
  this process; `AGENT_TLS_TERMINATED=true` attests to it. `tests/integration/https-listener.test.ts`
  is therefore not ported. The capability itself survives: setting `TLS_KEY_FILE` + `TLS_CERT_FILE`
  passes them to uvicorn's `ssl_keyfile`/`ssl_certfile`, and still satisfies the encryption-posture
  check exactly as in TypeScript.
- **Helmet → three headers.** `@fastify/helmet` is replaced by one middleware setting
  `X-Content-Type-Options: nosniff`, `Cache-Control: no-store` and `Pragma: no-cache` — the headers
  the TypeScript suite actually asserts. HSTS is a reverse-proxy concern here.
- **Rate limiting is hand-rolled** (`adapters/rate_limiter.py`, ~30 lines) because
  `@fastify/rate-limit` has no equivalent in this repo's dependency set. It keys on the JWT `sub`
  claim, so it is genuinely per-agent; the Fastify plugin runs at `onRequest`, before `request.user`
  exists, and so falls back to the client IP in practice.
- **The pipeline is synchronous.** The TypeScript `RequestPipeline` is `async` only because its
  `IAuditLogger` returns a Promise over what is a synchronous file append. The one genuinely async
  step — the upstream HTTP call — stays async, in the adapter.
- **Clocks are injected.** `SlidingWindowBreaker` and the rate limiter take a millisecond clock
  (defaulting to `time.monotonic`, never the wall clock); `FileAuditLogger` takes a time source for
  its `timestamp`. TypeScript calls `Date.now()` directly and fakes timers in the tests.
- **`YamlPolicyEngine` takes a parsed policy**, and the module-level `load_policy_file()` does the
  reading — so the class is pure. TypeScript has it the other way round, with an `Object.create`
  trick for the pure path.
- **Naming.** Python attributes are snake_case, but every *wire and on-disk* name is preserved via
  pydantic aliases: JWT claims (`allowedModels`, `maxTokens`, `dataBoundary`) and audit records
  (`agentId`, `policyViolations`, `requestHash`, `previousHash`, `entryHash`, `tokenCount`). The
  audit JSON is byte-compatible with the TypeScript writer, `JSON.stringify` key order and all.
  `PiiPattern`/`NamedPattern` (declared twice in TypeScript, same shape) become one `NamedPattern`.
- **`AGENT_TLS_TERMINATED=false` means false.** The TypeScript config uses `z.coerce.boolean()`,
  which follows JavaScript truthiness and reads the string `"false"` as *true*; that footgun is not
  reproduced. Empty env values are also treated as unset, because `.env.example` ships every key
  empty.
- **A malformed body returns `400`.** pydantic validates the chat-completion shape at the edge;
  TypeScript casts and lets the policy engine report a violation instead. Unknown fields still pass
  through untouched (`extra="allow"`) and are forwarded verbatim.
- **`PipelineResult.upstreamResponse` is dropped** — the TypeScript type declares it but nothing
  ever sets or reads it.
- **Regexes compile with `re.ASCII`**, so `\d`, `\w` and `\b` mean what they mean in JavaScript.
  The pattern strings themselves are copied verbatim, and `policies.yml` is byte-identical to the
  TypeScript file.
- **`main.py` runs offline by default** (wiring check + three sample requests) instead of always
  starting a listener, so the repo's keyless-green rule holds for the entry point too.

## License

MIT — see [LICENSE](../../../LICENSE).
