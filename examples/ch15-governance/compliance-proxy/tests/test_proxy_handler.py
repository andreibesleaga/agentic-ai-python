"""Port of `tests/unit/proxy-handler.test.ts`.

Vitest replaces `global.fetch`; this suite injects an `httpx.AsyncClient` bound
to a `MockTransport` instead — the collaborator is a constructor argument, so
no module attribute is patched and no socket is opened.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable

import httpx
import pytest
from adapters.proxy_handler import BadGatewayError, ProxyHandler, build_chat_completions_url
from fakes import FakeCircuitBreaker, UpstreamStub, make_config


def run(coro):  # type: ignore[no-untyped-def]
    return asyncio.run(coro)


def make_handler(
    responder: Callable[[httpx.Request], httpx.Response],
    *,
    transparency: bool = True,
    upstream_url: str = "https://api.openai.com",
) -> tuple[ProxyHandler, FakeCircuitBreaker, UpstreamStub]:
    stub = UpstreamStub(responder)
    breaker = FakeCircuitBreaker()
    handler = ProxyHandler(
        make_config(upstream_url=upstream_url),
        breaker,
        transparency,
        stub.client(),
    )
    return handler, breaker, stub


def json_ok(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, headers={"Content-Type": "application/json"}, json={"ok": True})


def test_forwards_successful_responses_and_records_success() -> None:
    handler, breaker, stub = make_handler(json_ok)

    response = run(handler.forward('{"model":"gpt-4o"}', "gpt-4o"))

    assert response.status == 200
    assert response.headers["X-AI-Provider"] == "openai"
    assert str(stub.requests[0].url) == "https://api.openai.com/v1/chat/completions"
    assert stub.requests[0].method == "POST"
    assert breaker.successes == 1
    assert breaker.failures == 0


def test_reuses_upstream_base_urls_that_already_end_with_v1() -> None:
    handler, _, stub = make_handler(json_ok, upstream_url="https://openrouter.ai/api/v1")

    run(handler.forward('{"model":"gpt-4o"}', "gpt-4o"))

    assert str(stub.requests[0].url) == "https://openrouter.ai/api/v1/chat/completions"


def test_records_failure_for_non_success_upstream_responses() -> None:
    def bad_gateway(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            502,
            headers={"Content-Type": "application/json"},
            json={"error": "bad gateway"},
        )

    handler, breaker, _ = make_handler(bad_gateway, upstream_url="https://openrouter.ai/api")

    response = run(handler.forward('{"model":"gpt-4o"}', "gpt-4o"))

    assert response.status == 502
    assert response.headers["X-AI-Provider"] == "openrouter"
    assert response.body == {"error": "bad gateway"}
    assert breaker.failures == 1


def test_sanitizes_non_json_upstream_error_bodies_and_preserves_the_status() -> None:
    def html_not_found(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            404,
            headers={"Content-Type": "text/html"},
            text="<!DOCTYPE html><html><body>Not Found</body></html>",
        )

    handler, breaker, _ = make_handler(html_not_found)

    response = run(handler.forward('{"model":"gpt-4o"}', "gpt-4o"))

    assert response.status == 404
    assert response.body == {
        "error": "UpstreamError",
        "message": 'Upstream returned status 404 with non-JSON content type "text/html"',
    }
    assert breaker.failures == 1


def test_rejects_successful_non_json_upstream_bodies_as_bad_gateway() -> None:
    def html_ok(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Type": "text/html"},
            text="<!DOCTYPE html><html><body>OK</body></html>",
        )

    handler, breaker, _ = make_handler(html_ok, transparency=False)

    with pytest.raises(BadGatewayError) as excinfo:
        run(handler.forward('{"model":"gpt-4o"}', "gpt-4o"))

    assert excinfo.value.status_code == 502
    assert excinfo.value.name == "BadGateway"
    assert str(excinfo.value) == 'Upstream returned unexpected non-JSON content type "text/html"'
    assert breaker.failures == 1
    assert breaker.successes == 0


def test_maps_upstream_transport_failures_to_bad_gateway_and_records_failure() -> None:
    def network_down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("network down", request=request)

    handler, breaker, _ = make_handler(network_down, transparency=False)

    with pytest.raises(BadGatewayError) as excinfo:
        run(handler.forward('{"model":"gpt-4o"}', "gpt-4o"))

    assert excinfo.value.status_code == 502
    assert str(excinfo.value) == "Upstream request failed"
    assert breaker.failures == 1


def test_rejects_an_empty_successful_upstream_body() -> None:
    def empty_ok(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Type": "application/json"}, text="")

    handler, breaker, _ = make_handler(empty_ok)

    with pytest.raises(BadGatewayError) as excinfo:
        run(handler.forward('{"model":"gpt-4o"}', "gpt-4o"))

    assert str(excinfo.value) == "Upstream returned an empty response body"
    assert breaker.failures == 1


def test_sanitizes_an_empty_error_body() -> None:
    def empty_error(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, headers={"Content-Type": "application/json"}, text="")

    handler, _, _ = make_handler(empty_error)

    response = run(handler.forward('{"model":"gpt-4o"}', "gpt-4o"))

    assert response.body == {
        "error": "UpstreamError",
        "message": "Upstream returned status 500 with an empty response body",
    }


def test_omits_transparency_headers_when_the_policy_disables_them() -> None:
    handler, _, _ = make_handler(json_ok, transparency=False)

    response = run(handler.forward('{"model":"gpt-4o"}', "gpt-4o"))

    assert response.headers == {}


def test_forwards_the_upstream_api_key_not_the_agent_token() -> None:
    handler, _, stub = make_handler(json_ok)

    run(handler.forward('{"model":"gpt-4o"}', "gpt-4o"))

    assert stub.requests[0].headers["authorization"] == "Bearer test-key"
    assert stub.requests[0].headers["content-type"] == "application/json"


@pytest.mark.parametrize(
    ("upstream", "expected"),
    [
        ("https://api.openai.com", "https://api.openai.com/v1/chat/completions"),
        ("https://api.openai.com/", "https://api.openai.com/v1/chat/completions"),
        ("https://openrouter.ai/api/v1", "https://openrouter.ai/api/v1/chat/completions"),
        (
            "https://gateway.example/v1/chat/completions",
            "https://gateway.example/v1/chat/completions",
        ),
    ],
)
def test_builds_the_chat_completions_url(upstream: str, expected: str) -> None:
    assert build_chat_completions_url(upstream) == expected
