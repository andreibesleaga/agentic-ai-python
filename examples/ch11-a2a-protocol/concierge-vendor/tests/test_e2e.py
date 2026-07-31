"""End-to-end: the Concierge driven in-process against a real Vendor socket.

Port of the TypeScript `src/test.ts` (the §11.8 acceptance criteria), plus the
two checks this repo asks for on top: the exact SSE frame sequence read off the
wire as bytes, and the 401 path as the Concierge experiences it.
"""

from __future__ import annotations

import io
import json
import re
import urllib.request
from typing import Any

import pytest
from concierge import ConciergeOptions, read_sse_events, run_concierge
from conftest import BEARER
from llm import template_summary
from main import main as demo_main
from test_vendor import SEND_RPC

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)

FALLBACK_TEXT = template_summary({"productId": "SKU-42", "inStock": 42, "leadTimeDays": 3})


def read_stream_body(base_url: str, bearer: str = BEARER) -> str:
    """POST message/stream and return the raw SSE body, bytes decoded as-is."""
    rpc = {**SEND_RPC, "method": "message/stream"}
    request = urllib.request.Request(
        f"{base_url}/a2a",
        data=json.dumps(rpc).encode(),
        method="POST",
        headers={"content-type": "application/json", "authorization": f"Bearer {bearer}"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        assert response.headers["content-type"] == "text/event-stream"
        assert response.headers["cache-control"] == "no-cache"
        return response.read().decode("utf-8")


# --- (c) the SSE frame sequence, as bytes -------------------------------


def test_sse_frames_are_working_then_artifact_then_completed(vendor: Any) -> None:
    body = read_stream_body(vendor.base_url)
    frames = [frame for frame in body.split("\n\n") if frame]

    assert len(frames) == 3
    assert all(frame.startswith("data: ") for frame in frames)
    assert body.endswith("\n\n")

    events = [json.loads(frame[len("data: ") :]) for frame in frames]
    assert [event["kind"] for event in events] == [
        "status-update",
        "artifact-update",
        "status-update",
    ]
    assert events[0]["status"] == {"state": "working"}
    assert events[2]["status"] == {"state": "completed"}
    assert events[1]["artifact"]["name"] == "inventory-status"

    task_ids = {event["taskId"] for event in events}
    assert len(task_ids) == 1
    assert UUID_RE.match(task_ids.pop())


def test_sse_payloads_use_javascript_compact_json(vendor: Any) -> None:
    """`JSON.stringify` emits no spaces; so does the port. A reader diffing the
    two servers' output should see identical bytes."""
    body = read_stream_body(vendor.base_url)
    assert '{"kind":"status-update"' in body
    assert '"status":{"state":"working"}' in body
    assert ", " not in body.split("\n\n")[0][len("data: ") :]


# --- the framer, independent of any socket ------------------------------


@pytest.mark.parametrize("chunk_size", [1, 3, 7, 4096])
def test_read_sse_events_reassembles_across_chunk_boundaries(chunk_size: int) -> None:
    raw = (
        b'data: {"kind":"status-update","taskId":"t","status":{"state":"working"}}\n\n'
        b'data: {"kind":"status-update","taskId":"t","status":{"state":"completed"}}\n\n'
    )
    events = list(read_sse_events(io.BytesIO(raw), chunk_size=chunk_size))
    assert [event["status"]["state"] for event in events] == ["working", "completed"]


def test_read_sse_events_skips_frames_without_a_data_line() -> None:
    raw = b': keep-alive comment\n\ndata: {"kind":"status-update","taskId":"t",'
    raw += b'"status":{"state":"completed"}}\n\n'
    events = list(read_sse_events(io.BytesIO(raw)))
    assert len(events) == 1


def test_read_sse_events_ignores_an_unterminated_trailing_frame() -> None:
    raw = b'data: {"kind":"status-update","taskId":"t","status":{"state":"working"}}\n\ndata: {"k'
    events = list(read_sse_events(io.BytesIO(raw)))
    assert len(events) == 1


# --- (a)(b)(c)(d) the full Concierge round trip -------------------------


def test_concierge_completes_the_full_round_trip(vendor: Any) -> None:
    result = run_concierge(
        ConciergeOptions(base_url=vendor.base_url, bearer=BEARER, product_id="SKU-42")
    )

    assert UUID_RE.match(result.task_id)
    assert result.observed_states == ["working", "completed"]
    assert result.artifact["name"] == "inventory-status"

    text_part, data_part = result.artifact["parts"]
    assert text_part == {"kind": "text", "text": FALLBACK_TEXT}
    assert data_part["data"] == {"productId": "SKU-42", "inStock": 42, "leadTimeDays": 3}


def test_concierge_echoes_whatever_product_id_it_asked_for(vendor: Any) -> None:
    result = run_concierge(
        ConciergeOptions(base_url=vendor.base_url, bearer=BEARER, product_id="SKU-999")
    )
    assert result.artifact["parts"][1]["data"]["productId"] == "SKU-999"


# --- (e) the 401 path, as the Concierge sees it -------------------------


def test_concierge_surfaces_the_401_as_a_stream_failure(vendor: Any) -> None:
    with pytest.raises(RuntimeError, match="message/stream failed: 401"):
        run_concierge(
            ConciergeOptions(base_url=vendor.base_url, bearer="wrong-token", product_id="SKU-42")
        )


# --- the demo entry point -----------------------------------------------


def test_main_runs_the_whole_demo_and_exits_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("VENDOR_PORT", raising=False)
    assert demo_main(["main.py", "SKU-42"]) == 0
