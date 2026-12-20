"""Vendor server — the four A2A v1.0 primitives over plain HTTP.

No SDK, no framework: `http.server.ThreadingHTTPServer`, `json` and `uuid`
only. This is the exact port of the TypeScript `src/vendor.ts`, and the wire
format is the deliverable — the TypeScript Concierge can be pointed at this
process unchanged:

  GET  /.well-known/agent-card.json   public, unauthenticated discovery
  POST /a2a                           bearer-gated JSON-RPC 2.0
       ├── message/send               one JSON response, task already completed
       └── message/stream             SSE: status-update(working)
                                           → artifact-update
                                           → status-update(completed)

Every JSON body is serialised with JS-compatible compact separators, so the
bytes on the wire match `JSON.stringify` character for character.
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import socketserver
import threading
import uuid
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, cast

from a2a_types import AgentCard, Artifact, DataPart, JsonRpcRequest, Message, Part, StreamEvent
from llm import InventoryFacts, Summarizer, summarize_inventory

DEFAULT_PORT = 8080
DEFAULT_BEARER_TOKEN = "dev-token"
DEFAULT_HOST = "127.0.0.1"

AGENT_CARD_PATH = "/.well-known/agent-card.json"
A2A_PATH = "/a2a"

# The deterministic facts the executor reports. Production would query a DB or
# an MCP tool here; the numbers are constants so the example is reproducible.
IN_STOCK = 42
LEAD_TIME_DAYS = 3

METHOD_NOT_FOUND = -32601

# A JSON-RPC request is a few hundred bytes. 1 MiB is far above any real one and
# far below what could exhaust memory, and it is checked before the body is read.
MAX_BODY_BYTES = 1_048_576

# Shown to clients in place of any internal error text; the detail goes to the log.
INTERNAL_ERROR_MESSAGE = "internal error"

log = logging.getLogger(__name__)

# How long `close()` can block: `serve_forever` only notices a shutdown request
# between polls. The stdlib default is 0.5 s, which is half a second of dead
# time per test teardown.
SHUTDOWN_POLL_SECONDS = 0.05


def build_agent_card(base_url: str) -> AgentCard:
    return {
        "name": "Vendor Inventory Agent",
        "description": "Reports stock levels and lead times for SKUs in our catalog.",
        "protocolVersion": "1.0.0",
        "url": f"{base_url}{A2A_PATH}",
        "capabilities": {"streaming": True, "pushNotifications": False},
        "skills": [
            {
                "id": "inventory_check",
                "name": "Inventory Check",
                "description": "Look up stock and lead time for a productId.",
                "tags": ["inventory", "supply-chain"],
                "inputModes": ["text"],
                "outputModes": ["text", "data"],
            }
        ],
        "additionalInterfaces": [{"url": f"{base_url}{A2A_PATH}", "transport": "JSONRPC"}],
    }


def run_inventory_executor(message: Message, summarize: Summarizer) -> Artifact:
    """The skill itself: read the requested productId out of the Message's
    data Part, produce structured facts, and let the LLM seam narrate them."""
    data_part = first_data_part(message.get("parts", []))
    product_id = data_part["data"].get("productId") if data_part else None
    if product_id is None:
        product_id = "UNKNOWN"

    facts: InventoryFacts = {
        "productId": product_id,
        "inStock": IN_STOCK,
        "leadTimeDays": LEAD_TIME_DAYS,
    }
    text = summarize(facts)

    return {
        "name": "inventory-status",
        "parts": [
            {"kind": "text", "text": text},
            {"kind": "data", "data": dict(facts)},
        ],
    }


def first_data_part(parts: list[Part]) -> DataPart | None:
    """The `parts.find(p => p.kind === "data")` narrowing, spelled in Python."""
    for part in parts:
        if part["kind"] == "data":
            return cast("DataPart", part)
    return None


def authorized(header: str | None, expected_token: str) -> bool:
    """`Authorization: Bearer <token>` — the only auth this example has."""
    if header is None:
        return False
    scheme, _, token = header.partition(" ")
    # Constant-time comparison: the time taken must not reveal how much matched.
    return scheme == "Bearer" and hmac.compare_digest(token.encode(), expected_token.encode())


def encode_json(payload: object) -> bytes:
    """Compact separators so the bytes match `JSON.stringify` exactly."""
    return json.dumps(payload, separators=(",", ":")).encode("utf-8")


@dataclass(frozen=True)
class VendorOptions:
    """Configuration, read once at the entry point and passed down."""

    port: int
    bearer_token: str
    host: str = DEFAULT_HOST
    summarize: Summarizer = summarize_inventory


class A2AHandler(BaseHTTPRequestHandler):
    """One request handler for both routes — the whole server surface."""

    protocol_version = "HTTP/1.1"

    # ---- routing ---------------------------------------------------------

    def do_GET(self) -> None:
        try:
            if self.path == AGENT_CARD_PATH:
                self._send_json(200, build_agent_card(self._base_url()))
                return
            self._send_empty(404)
        except Exception:  # mirrors vendor.ts's top-level try/catch
            self._send_internal_error()

    def do_POST(self) -> None:
        try:
            self._handle_post()
        except Exception:
            self._send_internal_error()

    def _handle_post(self) -> None:
        if self.path != A2A_PATH:
            self._send_empty(404)
            return
        if not authorized(self.headers.get("authorization"), self._options.bearer_token):
            self._send_json(401, {"error": "unauthorized"})
            return

        body = self._read_body()
        if body is None:
            return
        try:
            rpc = cast("JsonRpcRequest", json.loads(body))
        except json.JSONDecodeError:
            self._send_json(400, {"error": "invalid json"})
            return

        task_id = str(uuid.uuid4())  # §11.5: server-generated task ID.
        method = rpc.get("method")
        if method == "message/send":
            self._handle_send(rpc, task_id)
            return
        if method == "message/stream":
            self._handle_stream(rpc, task_id)
            return

        self._send_json(
            400,
            {
                "jsonrpc": "2.0",
                "id": rpc.get("id"),
                "error": {"code": METHOD_NOT_FOUND, "message": "method not found"},
            },
        )

    # ---- the two JSON-RPC methods ---------------------------------------

    def _handle_send(self, rpc: JsonRpcRequest, task_id: str) -> None:
        artifact = run_inventory_executor(rpc["params"]["message"], self._options.summarize)
        self._send_json(
            200,
            {
                "jsonrpc": "2.0",
                "id": rpc.get("id"),
                "result": {"id": task_id, "status": {"state": "completed"}, "artifact": artifact},
            },
        )

    def _handle_stream(self, rpc: JsonRpcRequest, task_id: str) -> None:
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.send_header("cache-control", "no-cache")
        # The stream's end IS the response's end, so the client reads to EOF.
        self.send_header("connection", "close")
        self.end_headers()

        self._write_sse(
            {"kind": "status-update", "taskId": task_id, "status": {"state": "working"}}
        )
        artifact = run_inventory_executor(rpc["params"]["message"], self._options.summarize)
        self._write_sse({"kind": "artifact-update", "taskId": task_id, "artifact": artifact})
        self._write_sse(
            {"kind": "status-update", "taskId": task_id, "status": {"state": "completed"}}
        )

    # ---- transport helpers ----------------------------------------------

    def _write_sse(self, event: StreamEvent) -> None:
        """One SSE frame: `data: <json>\\n\\n`, flushed immediately."""
        self.wfile.write(b"data: " + encode_json(event) + b"\n\n")
        self.wfile.flush()

    def _read_body(self) -> bytes | None:
        """The request body, or `None` after answering 400 or 413. The declared
        length is checked first, so an oversized body is never read."""
        declared = self.headers.get("content-length") or "0"
        if not (declared.isascii() and declared.isdigit()):  # HTTP allows ASCII digits only
            self.close_connection = True  # the body's length is unknown, so it cannot be skipped
            self._send_json(400, {"error": "invalid content-length"})
            return None
        length = int(declared)
        if length > MAX_BODY_BYTES:
            self.close_connection = True  # the unread body must not be parsed as the next request
            self._send_json(413, {"error": "payload too large"})
            return None
        return self.rfile.read(length)

    def _send_internal_error(self) -> None:
        """A fixed message for the client; the detail stays in the local log."""
        log.exception("vendor request failed")
        self._send_json(500, {"error": INTERNAL_ERROR_MESSAGE})

    def _send_json(self, status: int, body: object) -> None:
        payload = encode_json(body)
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _send_empty(self, status: int) -> None:
        self.send_response(status)
        self.send_header("content-length", "0")
        self.end_headers()

    def _base_url(self) -> str:
        return f"http://{self._options.host}:{self.server.server_address[1]}"

    @property
    def _options(self) -> VendorOptions:
        return cast("VendorServer", self.server).options

    def log_message(self, format: str, *args: Any) -> None:
        """Silence the default stderr access log — the TypeScript server has
        none, and test output should be the assertions, not request lines."""


class VendorServer(ThreadingHTTPServer):
    """Threading so an in-flight SSE stream never blocks the next request."""

    daemon_threads = True

    def __init__(self, options: VendorOptions) -> None:
        self.options = options
        super().__init__((options.host, options.port), A2AHandler)

    def server_bind(self) -> None:
        """Bind without `HTTPServer.server_bind`'s `socket.getfqdn()` call — a
        reverse-DNS lookup that only feeds CGI's `SERVER_NAME`, which this
        server never emits. Skipping it keeps startup instant and, more to the
        point, keeps an offline test run free of any name resolution."""
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class VendorHandle:
    """What `startVendor()` resolves to in TypeScript: where it listens, and
    how to stop it."""

    def __init__(self, server: VendorServer, thread: threading.Thread) -> None:
        self._server = server
        self._thread = thread

    @property
    def port(self) -> int:
        return int(self._server.server_address[1])

    @property
    def base_url(self) -> str:
        return f"http://{self._server.options.host}:{self.port}"

    def wait(self) -> None:
        """Block the caller until the server stops (used by the CLI)."""
        self._thread.join()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()


def start_vendor(options: VendorOptions) -> VendorHandle:
    """Bind, then serve on a background thread. The socket is listening before
    this returns, so callers (and tests on port 0) can read `port` at once."""
    server = VendorServer(options)
    thread = threading.Thread(
        target=server.serve_forever,
        kwargs={"poll_interval": SHUTDOWN_POLL_SECONDS},
        name="vendor",
        daemon=True,
    )
    thread.start()
    return VendorHandle(server, thread)


def options_from_env(default_port: int = DEFAULT_PORT) -> VendorOptions:
    """Configuration is read from the environment exactly once, here."""
    return VendorOptions(
        port=int(os.environ.get("VENDOR_PORT") or default_port),
        bearer_token=os.environ.get("VENDOR_BEARER_TOKEN") or DEFAULT_BEARER_TOKEN,
    )


def main() -> int:
    """CLI bootstrap — the long-running Vendor process (Terminal 1)."""
    handle = start_vendor(options_from_env())
    # flush=True: this banner is a long-running process's only output, and a
    # reader who pipes it into `tee` should not wait for the process to end.
    print(f"Vendor agent listening on {handle.base_url}", flush=True)
    print(f"Agent Card: {handle.base_url}{AGENT_CARD_PATH}", flush=True)
    try:
        handle.wait()
    except KeyboardInterrupt:
        print("\nVendor shutting down.")
    finally:
        handle.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
