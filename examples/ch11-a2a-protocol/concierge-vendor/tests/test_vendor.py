"""Vendor wire-format tests — the server surface, byte level.

Every case here talks to a real socket on an ephemeral port (see the `vendor`
fixture in `conftest.py`), because the wire format *is* the deliverable: a
TypeScript Concierge must be able to talk to this process unchanged.
"""

from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.request
from typing import Any

import pytest
from conftest import BEARER
from vendor import (
    MAX_BODY_BYTES,
    VendorOptions,
    authorized,
    build_agent_card,
    run_inventory_executor,
    start_vendor,
)

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)

SEND_RPC: dict[str, Any] = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "message/send",
    "params": {
        "message": {
            "messageId": "msg-1",
            "role": "user",
            "parts": [
                {"kind": "text", "text": "Check inventory."},
                {"kind": "data", "data": {"productId": "SKU-42"}},
            ],
        }
    },
}


def post_a2a(base_url: str, body: bytes, bearer: str | None = BEARER) -> tuple[int, bytes]:
    """POST /a2a, returning (status, body) without raising on 4xx."""
    headers = {"content-type": "application/json"}
    if bearer is not None:
        headers["authorization"] = f"Bearer {bearer}"
    request = urllib.request.Request(f"{base_url}/a2a", data=body, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def get(base_url: str, path: str) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(f"{base_url}{path}", timeout=10) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


# --- (a) Agent Card discovery -------------------------------------------


def test_agent_card_is_served_unauthenticated(vendor: Any) -> None:
    status, body = get(vendor.base_url, "/.well-known/agent-card.json")
    card = json.loads(body)

    assert status == 200
    assert card["name"] == "Vendor Inventory Agent"
    assert card["protocolVersion"] == "1.0.0"
    assert card["skills"][0]["id"] == "inventory_check"
    assert card["capabilities"]["streaming"] is True
    assert card["capabilities"]["pushNotifications"] is False
    assert card["additionalInterfaces"][0]["transport"] == "JSONRPC"
    assert card["url"] == f"{vendor.base_url}/a2a"


def test_agent_card_advertises_its_own_ephemeral_port(vendor: Any) -> None:
    _, body = get(vendor.base_url, "/.well-known/agent-card.json")
    assert json.loads(body)["url"] == f"http://127.0.0.1:{vendor.port}/a2a"


def test_build_agent_card_shape_is_stable() -> None:
    card = build_agent_card("http://example.test")
    assert card["url"] == "http://example.test/a2a"
    assert card["skills"][0]["inputModes"] == ["text"]
    assert card["skills"][0]["outputModes"] == ["text", "data"]
    assert card["skills"][0]["tags"] == ["inventory", "supply-chain"]


# --- (e) bearer gating ---------------------------------------------------


@pytest.mark.parametrize("bearer", [None, "wrong"])
def test_a2a_rejects_missing_and_wrong_bearer(vendor: Any, bearer: str | None) -> None:
    status, body = post_a2a(vendor.base_url, json.dumps(SEND_RPC).encode(), bearer=bearer)
    assert status == 401
    assert json.loads(body) == {"error": "unauthorized"}


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, False),
        ("", False),
        ("token", False),
        ("Basic token", False),
        ("bearer token", False),
        ("Bearer wrong", False),
        ("Bearer tokén", False),
        ("Bearer token", True),
    ],
)
def test_authorized_predicate(header: str | None, expected: bool) -> None:
    assert authorized(header, "token") is expected


# --- message/send --------------------------------------------------------


def test_message_send_returns_a_completed_task(vendor: Any) -> None:
    status, body = post_a2a(vendor.base_url, json.dumps(SEND_RPC).encode())
    envelope = json.loads(body)

    assert status == 200
    assert envelope["jsonrpc"] == "2.0"
    assert envelope["id"] == 1
    result = envelope["result"]
    assert UUID_RE.match(result["id"])
    assert result["status"] == {"state": "completed"}
    assert result["artifact"]["name"] == "inventory-status"
    assert result["artifact"]["parts"][0] == {
        "kind": "text",
        "text": "Stock for SKU-42: 42 units, 3-day lead time.",
    }
    assert result["artifact"]["parts"][1] == {
        "kind": "data",
        "data": {"productId": "SKU-42", "inStock": 42, "leadTimeDays": 3},
    }


def test_each_request_gets_a_fresh_server_generated_task_id(vendor: Any) -> None:
    first = json.loads(post_a2a(vendor.base_url, json.dumps(SEND_RPC).encode())[1])
    second = json.loads(post_a2a(vendor.base_url, json.dumps(SEND_RPC).encode())[1])
    assert first["result"]["id"] != second["result"]["id"]


# --- error paths ---------------------------------------------------------


def test_unknown_method_returns_json_rpc_method_not_found(vendor: Any) -> None:
    rpc = {**SEND_RPC, "method": "tasks/cancel"}
    status, body = post_a2a(vendor.base_url, json.dumps(rpc).encode())

    assert status == 400
    assert json.loads(body) == {
        "jsonrpc": "2.0",
        "id": 1,
        "error": {"code": -32601, "message": "method not found"},
    }


def test_invalid_json_body_returns_400(vendor: Any) -> None:
    status, body = post_a2a(vendor.base_url, b"{not json")
    assert status == 400
    assert json.loads(body) == {"error": "invalid json"}


def test_unknown_paths_return_404(vendor: Any) -> None:
    assert get(vendor.base_url, "/nope")[0] == 404
    assert get(vendor.base_url, "/a2a")[0] == 404  # discovery route is GET-only
    assert post_a2a(vendor.base_url, json.dumps(SEND_RPC).encode())[0] == 200


def test_a_declared_body_over_the_cap_is_refused_with_413_without_reading_it(vendor: Any) -> None:
    """Only the headers are sent: a server that tried to read the body would hang."""
    connection = http.client.HTTPConnection("127.0.0.1", vendor.port, timeout=5)
    try:
        connection.putrequest("POST", "/a2a")
        connection.putheader("authorization", f"Bearer {BEARER}")
        connection.putheader("content-length", str(MAX_BODY_BYTES + 1))
        connection.endheaders()
        response = connection.getresponse()
        assert response.status == 413
        assert json.loads(response.read()) == {"error": "payload too large"}
    finally:
        connection.close()


@pytest.mark.parametrize("declared", ["abc", "+1", "-1", "1_000"])
def test_a_content_length_that_is_not_plain_digits_returns_400(vendor: Any, declared: str) -> None:
    connection = http.client.HTTPConnection("127.0.0.1", vendor.port, timeout=5)
    try:
        connection.putrequest("POST", "/a2a")
        connection.putheader("authorization", f"Bearer {BEARER}")
        connection.putheader("content-length", declared)
        connection.endheaders()
        assert connection.getresponse().status == 400
    finally:
        connection.close()


def test_an_internal_error_is_not_echoed_to_the_client() -> None:
    def failing(_facts: Any) -> str:
        raise RuntimeError("secret internal detail")

    handle = start_vendor(VendorOptions(port=0, bearer_token=BEARER, summarize=failing))
    try:
        status, body = post_a2a(handle.base_url, json.dumps(SEND_RPC).encode())
    finally:
        handle.close()
    assert status == 500
    assert json.loads(body) == {"error": "internal error"}
    assert b"secret" not in body


# --- the executor, without a socket -------------------------------------


def test_executor_defaults_to_unknown_product_without_a_data_part() -> None:
    message: Any = {
        "messageId": "m",
        "role": "user",
        "parts": [{"kind": "text", "text": "no data part here"}],
    }
    artifact = run_inventory_executor(message, lambda facts: facts["productId"])
    assert artifact["parts"][1]["data"] == {
        "productId": "UNKNOWN",
        "inStock": 42,
        "leadTimeDays": 3,
    }
    assert artifact["parts"][0]["text"] == "UNKNOWN"
