"""The HTTP surface. Port of `src/adapters/server.ts` (Fastify → FastAPI).

A deliberately thin adapter: it decodes bytes into typed objects, applies the
transport-level guards Fastify got from plugins (body cap, JWT, rate limit,
security headers, CORS), hands the request to `RequestPipeline`, and turns the
result back into a response. Every *policy* decision happens inside the
pipeline — nothing here votes on whether a request is compliant.

TLS is not terminated here. The README explains the deployment assumption: a
reverse proxy or service mesh terminates HTTPS in front of this process, and
`AGENT_TLS_TERMINATED=true` attests to it.
"""

from __future__ import annotations

import json
import math
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass

import jwt
from application.request_pipeline import RequestPipeline
from config import Config
from domain.types import ChatCompletionRequest, JwtClaims, PipelineResult
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from infrastructure.file_audit_logger import canonical_json

from adapters.proxy_handler import BadGatewayError, ProxyHandler
from adapters.rate_limiter import SlidingWindowRateLimiter

# 1 MB, as in the TypeScript `bodyLimit` — an oversized prompt is a denial-of-
# service vector long before it is a policy question.
MAX_BODY_BYTES = 1_048_576
JWT_ALGORITHM = "HS256"
CORS_MAX_AGE_SECONDS = 86_400


@dataclass(frozen=True)
class ProxyServices:
    """Everything the completions route needs, wired by the composition root."""

    config: Config
    pipeline: RequestPipeline
    proxy_handler: ProxyHandler
    rate_limiter: SlidingWindowRateLimiter


def harden(app: FastAPI) -> None:
    """What `@fastify/helmet` and `@fastify/cors` did: no cross-origin, no caching, no sniffing."""
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[],  # machine-to-machine API: no browser origin is allowed
        allow_methods=["POST", "GET"],
        allow_headers=["Authorization", "Content-Type"],
        max_age=CORS_MAX_AGE_SECONDS,
    )

    @app.middleware("http")
    async def security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
        return response


def build_app(
    *,
    config: Config,
    pipeline: RequestPipeline,
    proxy_handler: ProxyHandler,
    rate_limiter: SlidingWindowRateLimiter,
) -> FastAPI:
    services = ProxyServices(config, pipeline, proxy_handler, rate_limiter)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        await proxy_handler.client.aclose()

    app = FastAPI(title="compliance-proxy", version="1.0", lifespan=lifespan)
    harden(app)

    @app.exception_handler(Exception)
    async def unhandled_error(_request: Request, _exc: Exception) -> JSONResponse:
        """Never leak a stack trace to a caller."""
        return error_response(500, "InternalError", "Internal server error")

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/v1/chat/completions")
    async def chat_completions(request: Request) -> Response:
        return await handle_completion(request, services)

    return app


async def handle_completion(request: Request, services: ProxyServices) -> Response:
    """The guard sequence, in order. Each gate returns early; none of them decides policy."""
    raw = await read_capped_body(request)
    if raw is None:
        # The unread body must not be parsed as the next request on this connection.
        response = error_response(413, "PayloadTooLarge", "Request payload exceeds 1 MB")
        response.headers["connection"] = "close"
        return response

    claims = authenticate(request.headers.get("authorization"), services.config.jwt_secret)
    if claims is None:
        return error_response(401, "Unauthorized", "Invalid or missing JWT token")

    retry_after_ms = services.rate_limiter.check(claims.sub)
    if retry_after_ms is not None:
        return rate_limited_response(retry_after_ms)

    decoded = decode_request(raw)
    if decoded is None:
        return error_response(400, "BadRequest", "Body is not a valid chat completion request")

    body, raw_body = decoded
    result = services.pipeline.process(claims, body, raw_body)
    if result.action == "blocked":
        return blocked_response(result)

    return await forward_upstream(
        services.proxy_handler, result.forward_body or raw_body, body.model
    )


async def read_capped_body(request: Request) -> bytes | None:
    """The body, or `None` if it is over `MAX_BODY_BYTES`.

    The declared `Content-Length` is checked first, and a streamed body is
    abandoned at the first chunk that would pass the cap, before that chunk is
    copied, so no more than the cap is ever held.
    """
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > MAX_BODY_BYTES:
        return None
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY_BYTES:
            return None
        body += chunk
    return bytes(body)


def authenticate(authorization: str | None, secret: str) -> JwtClaims | None:
    """Verify the bearer token; `None` means 401. Signature *and* `exp` are checked."""
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = jwt.decode(token, secret, algorithms=[JWT_ALGORITHM])
        return JwtClaims.model_validate(payload)
    except (jwt.PyJWTError, ValueError):
        return None


def decode_request(raw: bytes) -> tuple[ChatCompletionRequest, str] | None:
    """Parse once, then keep both views: the typed one to inspect, the text to forward.

    The forwarded text and the text the audit log hashes are the same string,
    so the record provably describes what the upstream received.
    """
    try:
        payload = json.loads(raw)
        return ChatCompletionRequest.model_validate(payload), canonical_json(payload)
    except ValueError:  # json.JSONDecodeError and pydantic's ValidationError
        return None


async def forward_upstream(handler: ProxyHandler, raw_body: str, model: str) -> Response:
    try:
        upstream = await handler.forward(raw_body, model)
    except BadGatewayError as exc:
        return error_response(exc.status_code, exc.name, str(exc))
    return JSONResponse(
        status_code=upstream.status,
        content=upstream.body,
        headers=upstream.headers,
    )


def blocked_response(result: PipelineResult) -> JSONResponse:
    return JSONResponse(
        status_code=result.status_code,
        content={
            "error": "ComplianceBlocked",
            "message": result.reason,
            "violations": result.violations,
        },
    )


def rate_limited_response(retry_after_ms: float) -> JSONResponse:
    seconds = math.ceil(retry_after_ms / 1000)
    return JSONResponse(
        status_code=429,
        content={
            "error": "RateLimited",
            "message": f"Rate limit exceeded. Retry after {seconds}s",
            "statusCode": 429,
        },
    )


def error_response(status_code: int, error: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": error, "message": message})
