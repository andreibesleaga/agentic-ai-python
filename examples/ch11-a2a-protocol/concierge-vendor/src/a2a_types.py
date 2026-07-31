"""The four A2A v1.0 primitives, hand-typed for the standard-library port.

These mirror §11.3 (Card / Task / Message / Artifact) and §11.5 (Unified Parts),
and are a 1:1 port of the TypeScript `src/types.ts`. (The file is `a2a_types.py`
rather than `types.py` because this example's `src/` goes on `sys.path`, and a
module literally named `types` would be unimportable — the stdlib `types` is
already in `sys.modules` before any of our code runs.)

They are ``TypedDict``s rather than dataclasses on purpose: every one of these
shapes *is* a JSON object on the wire, so the Python object and the wire object
are the same thing — including the camelCase key names (``messageId``,
``protocolVersion``, ``inputModes``, ``taskId``, …). A dataclass would have
forced a snake_case layer plus a serializer, and in an example whose whole point
is the wire format, that indirection would hide the deliverable.
"""

from __future__ import annotations

from typing import Any, Literal, NotRequired, TypedDict


class TextPart(TypedDict):
    kind: Literal["text"]
    text: str


class DataPart(TypedDict):
    kind: Literal["data"]
    data: dict[str, Any]


Part = TextPart | DataPart


class Skill(TypedDict):
    id: str
    name: str
    description: str
    tags: list[str]
    inputModes: list[str]
    outputModes: list[str]


class AgentInterface(TypedDict):
    url: str
    transport: Literal["JSONRPC", "REST", "GRPC"]


class Capabilities(TypedDict):
    streaming: bool
    pushNotifications: bool


class AgentCard(TypedDict):
    name: str
    description: str
    protocolVersion: str
    url: str
    capabilities: Capabilities
    skills: list[Skill]
    additionalInterfaces: list[AgentInterface]


class Message(TypedDict):
    messageId: str
    role: Literal["user", "agent"]
    parts: list[Part]


class Artifact(TypedDict):
    name: str
    parts: list[Part]


TaskState = Literal["pending", "working", "completed", "canceled", "failed"]


class TaskStatus(TypedDict):
    state: TaskState


class Task(TypedDict):
    id: str
    status: TaskStatus
    artifact: NotRequired[Artifact]


# SSE event envelope the Vendor streams to the Concierge.
class StatusUpdateEvent(TypedDict):
    kind: Literal["status-update"]
    taskId: str
    status: TaskStatus


class ArtifactUpdateEvent(TypedDict):
    kind: Literal["artifact-update"]
    taskId: str
    artifact: Artifact


StreamEvent = StatusUpdateEvent | ArtifactUpdateEvent


# JSON-RPC 2.0 shapes for message/send and message/stream.
class JsonRpcParams(TypedDict):
    message: Message


class JsonRpcRequest(TypedDict):
    jsonrpc: Literal["2.0"]
    id: str | int
    method: Literal["message/send", "message/stream"]
    params: JsonRpcParams


class JsonRpcError(TypedDict):
    code: int
    message: str


class JsonRpcResponse(TypedDict):
    jsonrpc: Literal["2.0"]
    id: str | int
    result: NotRequired[Task]
    error: NotRequired[JsonRpcError]
