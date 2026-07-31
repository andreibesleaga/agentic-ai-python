"""Concierge client — discovers the Vendor's Agent Card, sends an A2A task,
streams the response over SSE, and ingests the returned Artifact.

Port of the TypeScript `src/concierge.ts`. The interesting part is
:func:`read_sse_events`: SSE is a *byte* protocol, not a message protocol, so
the frames arrive split across arbitrary chunk boundaries and the client is the
one that must re-assemble them. The framer here is the exact translation of the
TypeScript async generator — accumulate, split on a blank line (`\\n\\n`), keep
the `data:` lines, join them with newlines, parse.

Stdlib only: `urllib.request` for both calls, with `read1()` for genuinely
incremental reads (`read()` would block until the whole body arrived, which
would defeat the point of streaming).
"""

from __future__ import annotations

import codecs
import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from io import BufferedIOBase
from typing import cast

from a2a_types import AgentCard, Artifact, DataPart, JsonRpcRequest, StreamEvent, TextPart

REQUIRED_SKILL_ID = "inventory_check"
REQUIRED_TRANSPORT = "JSONRPC"
AGENT_CARD_PATH = "/.well-known/agent-card.json"
DEFAULT_PORT = 8080
DEFAULT_BEARER_TOKEN = "dev-token"
DEFAULT_PRODUCT_ID = "SKU-42"
REQUEST_TEXT = "Check inventory and lead time for the requested SKU."
CHUNK_SIZE = 1024
REQUEST_TIMEOUT_SECONDS = 30


@dataclass(frozen=True)
class ConciergeOptions:
    base_url: str
    bearer: str
    product_id: str


@dataclass(frozen=True)
class ConciergeResult:
    task_id: str
    artifact: Artifact
    observed_states: list[str]


def fetch_agent_card(base_url: str) -> AgentCard:
    """Step 1 of any A2A conversation: the public, unauthenticated Card."""
    try:
        with urllib.request.urlopen(
            f"{base_url}{AGENT_CARD_PATH}", timeout=REQUEST_TIMEOUT_SECONDS
        ) as response:
            return cast("AgentCard", json.loads(response.read().decode("utf-8")))
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Agent Card fetch failed: {error.code}") from error


def build_stream_request(product_id: str) -> JsonRpcRequest:
    """The JSON-RPC 2.0 envelope, with a Message carrying both Part kinds."""
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "message/stream",
        "params": {
            "message": {
                "messageId": str(uuid.uuid4()),
                "role": "user",
                "parts": [
                    {"kind": "text", "text": REQUEST_TEXT},
                    {"kind": "data", "data": {"productId": product_id}},
                ],
            }
        },
    }


def parse_sse_frame(raw: str) -> StreamEvent | None:
    """One `\\n\\n`-delimited frame → one event. Frames with no `data:` line
    (SSE comments, bare `event:` lines) are skipped, as in the original."""
    data_lines = [line for line in raw.split("\n") if line.startswith("data:")]
    if not data_lines:
        return None
    payload = "\n".join(line[len("data:") :].lstrip() for line in data_lines)
    return cast("StreamEvent", json.loads(payload))


def read_sse_events(stream: BufferedIOBase, chunk_size: int = CHUNK_SIZE) -> Iterator[StreamEvent]:
    """Frame an SSE byte stream into successive `data:` payloads."""
    decoder = codecs.getincrementaldecoder("utf-8")()
    buffer = ""
    while True:
        chunk = stream.read1(chunk_size)
        if not chunk:
            break
        buffer += decoder.decode(chunk)
        while (separator := buffer.find("\n\n")) != -1:
            raw, buffer = buffer[:separator], buffer[separator + 2 :]
            event = parse_sse_frame(raw)
            if event is not None:
                yield event


def open_stream(url: str, bearer: str, rpc: JsonRpcRequest) -> BufferedIOBase:
    """POST the JSON-RPC request and hand back the still-open SSE body."""
    request = urllib.request.Request(
        url,
        data=json.dumps(rpc, separators=(",", ":")).encode("utf-8"),
        method="POST",
        headers={"content-type": "application/json", "authorization": f"Bearer {bearer}"},
    )
    try:
        response = urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS)
        return cast("BufferedIOBase", response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"message/stream failed: {error.code}") from error


def _text_of(artifact: Artifact) -> str | None:
    part = next((p for p in artifact["parts"] if p["kind"] == "text"), None)
    return cast("TextPart", part)["text"] if part else None


def _data_of(artifact: Artifact) -> dict[str, object] | None:
    part = next((p for p in artifact["parts"] if p["kind"] == "data"), None)
    return cast("DataPart", part)["data"] if part else None


def consume_stream(stream: BufferedIOBase) -> ConciergeResult:
    """Drive the event loop to the terminal state, narrating as it goes."""
    observed_states: list[str] = []
    task_id: str | None = None
    artifact: Artifact | None = None

    for event in read_sse_events(stream):
        if event["kind"] == "status-update":
            task_id = task_id or event["taskId"]
            observed_states.append(event["status"]["state"])
            print(f"Task {event['taskId']} status: {event['status']['state']}")
        elif event["kind"] == "artifact-update":
            task_id = task_id or event["taskId"]
            artifact = event["artifact"]
            text = _text_of(artifact)
            data = _data_of(artifact)
            if text:
                print(f"Artifact text: {text}")
            if data:
                print(f"Artifact data: {json.dumps(data, separators=(',', ':'))}")

    if not task_id or artifact is None:
        raise RuntimeError("Stream ended without taskId or artifact")
    return ConciergeResult(task_id=task_id, artifact=artifact, observed_states=observed_states)


def run_concierge(options: ConciergeOptions) -> ConciergeResult:
    """Discovery → typed Message → SSE stream → Artifact, in that order."""
    card = fetch_agent_card(options.base_url)

    skill = next((s for s in card["skills"] if s["id"] == REQUIRED_SKILL_ID), None)
    if skill is None:
        raise RuntimeError(f"Vendor does not expose {REQUIRED_SKILL_ID} skill")

    interface = next(
        (i for i in card["additionalInterfaces"] if i["transport"] == REQUIRED_TRANSPORT), None
    )
    if interface is None:
        raise RuntimeError("Vendor does not advertise a JSON-RPC interface")

    print(f"Discovered Agent Card → {card['name']} | Skill: {skill['id']}")

    stream = open_stream(interface["url"], options.bearer, build_stream_request(options.product_id))
    try:
        return consume_stream(stream)
    finally:
        stream.close()


def options_from_env(product_id: str) -> ConciergeOptions:
    """Configuration is read from the environment exactly once, here."""
    port = os.environ.get("VENDOR_PORT") or DEFAULT_PORT
    base_url = os.environ.get("VENDOR_BASE_URL") or f"http://127.0.0.1:{port}"
    return ConciergeOptions(
        base_url=base_url,
        bearer=os.environ.get("VENDOR_BEARER_TOKEN") or DEFAULT_BEARER_TOKEN,
        product_id=product_id,
    )


def main(argv: list[str]) -> int:
    """CLI bootstrap — the Concierge run against an already-running Vendor."""
    product_id = argv[1] if len(argv) > 1 else DEFAULT_PRODUCT_ID
    try:
        result = run_concierge(options_from_env(product_id))
    except Exception as error:
        print(f"Concierge failed: {error}", file=sys.stderr)
        return 1
    print(f"\nDone. Task {result.task_id} reached terminal state.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
