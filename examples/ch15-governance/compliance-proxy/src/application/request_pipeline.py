"""The compliance guard chain. Port of `src/application/request-pipeline.ts`.

Order is the whole design: **circuit breaker → semantic firewall → policy
engine → forward**. Each gate short-circuits, so a tripped breaker costs one
comparison and never runs a regex; an injection never reaches the policy
engine. An audit record is written for *every* request, allowed or blocked —
that is what makes the log admissible evidence rather than a debug aid.

The TypeScript original is `async` only because its `IAuditLogger` returns a
Promise; the append itself is synchronous there too. This port keeps the
pipeline synchronous — the only genuinely asynchronous step in the proxy is the
upstream HTTP call, which lives in the adapter layer.
"""

from __future__ import annotations

import json

from domain.audit_logger import AuditInput, AuditLogger
from domain.circuit_breaker import CircuitBreaker
from domain.policy_engine import PolicyEngine
from domain.semantic_firewall import SemanticFirewall
from domain.types import ChatCompletionRequest, JwtClaims, PipelineResult

CIRCUIT_OPEN_REASON = "Circuit breaker is open — upstream temporarily unavailable"
FIREWALL_FALLBACK_VIOLATION = "Prompt injection detected"


def with_max_tokens(raw_body: str, max_tokens: int | None) -> str | None:
    """`raw_body` with `max_tokens` added, in the same compact form, or `None` if there is none."""
    if max_tokens is None:
        return None
    payload = json.loads(raw_body)
    payload["max_tokens"] = max_tokens
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


class RequestPipeline:
    def __init__(
        self,
        *,
        firewall: SemanticFirewall,
        circuit_breaker: CircuitBreaker,
        policy_engine: PolicyEngine,
        audit_logger: AuditLogger,
        content_safety_enabled: bool,
    ) -> None:
        self.firewall = firewall
        self.circuit_breaker = circuit_breaker
        self.policy_engine = policy_engine
        self.audit_logger = audit_logger
        self.content_safety_enabled = content_safety_enabled

    def process(
        self,
        claims: JwtClaims,
        body: ChatCompletionRequest,
        raw_body: str,
    ) -> PipelineResult:
        # 1. Circuit breaker — short-circuit before any evaluation.
        if self.circuit_breaker.is_open():
            return self._block(claims, body, raw_body, 503, CIRCUIT_OPEN_REASON, [])

        # 2. Semantic firewall — prompt injection and blocked-pattern detection.
        if self.content_safety_enabled:
            verdict = self.firewall.evaluate(body)
            if not verdict.allowed:
                violations = [verdict.reason or FIREWALL_FALLBACK_VIOLATION]
                return self._block(claims, body, raw_body, 403, verdict.reason, violations)

        # 3. Policy engine — YAML rule evaluation. When the request names no
        #    `max_tokens`, the result carries the role's cap to add.
        policy_result = self.policy_engine.evaluate(claims, body)
        if not policy_result.allowed:
            reason = f"Policy violation: {'; '.join(policy_result.violations)}"
            return self._block(claims, body, raw_body, 403, reason, policy_result.violations)

        # 4. All guards passed — the request may be forwarded. If the policy
        #    added `max_tokens`, the forwarded text, and so the audit hash, carries it.
        added_cap = policy_result.max_tokens if body.max_tokens is None else None
        forward_body = with_max_tokens(raw_body, added_cap)
        raw_body = forward_body or raw_body
        self.audit_logger.log(
            AuditInput(
                agent_id=claims.sub,
                action="forwarded",
                model=body.model,
                token_count=body.max_tokens if added_cap is None else added_cap,
                policy_violations=[],
            ),
            raw_body,
        )
        return PipelineResult(
            action="forwarded",
            status_code=200,
            violations=[],
            forward_body=forward_body,
        )

    def _block(
        self,
        claims: JwtClaims,
        body: ChatCompletionRequest,
        raw_body: str,
        status_code: int,
        reason: str | None,
        violations: list[str],
    ) -> PipelineResult:
        self.audit_logger.log(
            AuditInput(
                agent_id=claims.sub,
                action="blocked",
                model=body.model,
                reason=reason,
                policy_violations=violations,
            ),
            raw_body,
        )
        return PipelineResult(
            action="blocked",
            status_code=status_code,
            violations=violations,
            reason=reason,
        )
