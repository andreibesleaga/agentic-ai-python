"""Upstream forwarding. Port of `src/adapters/proxy-handler.ts`.

The only place in the proxy that opens a socket, and therefore the only place
that is `async`. Three jobs: build the upstream URL, refuse to relay anything
that is not JSON, and tell the circuit breaker how the call went.

The `httpx.AsyncClient` is injected, so tests drive this class through
`httpx.MockTransport` — no sockets, no monkeypatching of a module global.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

import httpx
from config import Config
from domain.circuit_breaker import CircuitBreaker

CHAT_COMPLETIONS_SUFFIX = "/chat/completions"
V1_SUFFIX = "/v1"

JSON_CONTENT_TYPE = re.compile(
    r"(^|\s|;)(application/json|[\w.+-]+/[\w.+-]+\+json)(;|$)",
    re.IGNORECASE,
)


class BadGatewayError(Exception):
    """Upstream answered with something we refuse to relay. Always a 502."""

    status_code = 502
    name = "BadGateway"


@dataclass(frozen=True)
class ProxyResponse:
    """What the adapter should send back to the agent."""

    status: int
    headers: dict[str, str]
    body: object


def build_chat_completions_url(upstream_url: str) -> str:
    """Accept `https://host`, `https://host/api/v1` or a full completions URL."""
    parts = urlsplit(upstream_url)
    path = parts.path.rstrip("/")

    if path.endswith(CHAT_COMPLETIONS_SUFFIX):
        return urlunsplit(parts._replace(path=path))
    if path.endswith(V1_SUFFIX):
        return urlunsplit(parts._replace(path=path + CHAT_COMPLETIONS_SUFFIX))

    joined = re.sub(r"/+", "/", f"{path}{V1_SUFFIX}{CHAT_COMPLETIONS_SUFFIX}")
    return urlunsplit(parts._replace(path=joined))


def is_json_content_type(content_type: str) -> bool:
    return JSON_CONTENT_TYPE.search(content_type) is not None


def build_upstream_error_body(status: int, content_type: str, raw_body: str) -> dict[str, str]:
    """A sanitised stand-in for an upstream error page — never relay HTML."""
    if not raw_body.strip():
        message = f"Upstream returned status {status} with an empty response body"
    elif content_type:
        message = (
            f'Upstream returned status {status} with non-JSON content type "{content_type}"'
        )
    else:
        message = f"Upstream returned status {status} without a JSON response body"
    return {"error": "UpstreamError", "message": message}


class ProxyHandler:
    def __init__(
        self,
        config: Config,
        circuit_breaker: CircuitBreaker,
        transparency_headers: bool,
        client: httpx.AsyncClient,
    ) -> None:
        self.config = config
        self.circuit_breaker = circuit_breaker
        self.transparency_headers = transparency_headers
        self.client = client

    async def forward(self, request_body: str, model: str) -> ProxyResponse:
        url = build_chat_completions_url(self.config.upstream_url)
        try:
            response = await self.client.post(
                url,
                content=request_body.encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.config.upstream_api_key}",
                },
            )
            body = self._parse_upstream_body(response)
        except BadGatewayError:
            # Raised by the parser above: the call itself succeeded but the
            # payload is unusable, which still counts against the breaker.
            self.circuit_breaker.record_failure()
            raise
        except httpx.HTTPError as exc:
            self.circuit_breaker.record_failure()
            raise BadGatewayError("Upstream request failed") from exc

        if response.is_success:
            self.circuit_breaker.record_success()
        else:
            self.circuit_breaker.record_failure()

        return ProxyResponse(response.status_code, self._response_headers(model), body)

    def _response_headers(self, model: str) -> dict[str, str]:
        """EU AI Act transparency: say which model produced the answer."""
        if not self.transparency_headers:
            return {}
        return {
            "X-AI-Provider": _provider_name(self.config.upstream_url),
            "X-AI-Model": model,
            "X-AI-Generated": "true",
            "X-Compliance-Proxy": "compliance-proxy/1.0",
        }

    def _parse_upstream_body(self, response: httpx.Response) -> object:
        content_type = response.headers.get("content-type", "").lower()
        raw_body = response.text
        ok = response.is_success

        if not raw_body.strip():
            if ok:
                raise BadGatewayError("Upstream returned an empty response body")
            return build_upstream_error_body(response.status_code, content_type, raw_body)

        if is_json_content_type(content_type):
            try:
                return response.json()
            except ValueError as exc:
                raise BadGatewayError("Upstream returned invalid JSON") from exc

        if ok:
            raise BadGatewayError(
                f'Upstream returned unexpected non-JSON content type "{content_type or "unknown"}"'
            )
        return build_upstream_error_body(response.status_code, content_type, raw_body)


def _provider_name(upstream_url: str) -> str:
    """`https://api.openai.com` → `openai`; used for `X-AI-Provider`."""
    hostname = urlsplit(upstream_url).hostname or ""
    hostname = re.sub(r"^api\.", "", hostname)
    return re.sub(r"\.(com|ai|io|org)$", "", hostname)


__all__ = [
    "BadGatewayError",
    "ProxyHandler",
    "ProxyResponse",
    "build_chat_completions_url",
    "build_upstream_error_body",
    "is_json_content_type",
]
