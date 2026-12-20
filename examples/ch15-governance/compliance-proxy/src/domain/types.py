"""Data contracts shared by every layer. Port of `src/domain/types.ts`.

Two naming rules apply here, and they are deliberate:

* **Python attributes are snake_case.** `entry.agent_id`, not `entry.agentId`.
* **Wire and on-disk formats keep the TypeScript spelling**, via pydantic
  aliases. JWT claims (`allowedModels`, `maxTokens`, `dataBoundary`) and audit
  records (`agentId`, `policyViolations`, `previousHash`, `entryHash`, …) are
  contracts with the outside world — a token minted by the TypeScript example
  is accepted here, and an audit file written here is readable there.

Everything in this module is inert data. No I/O, no clock, no environment: the
two `Callable` aliases below are how a clock is *passed in* to the components
that need one, never how one is read.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Milliseconds since some fixed origin. Production passes a monotonic clock
# (see `infrastructure.sliding_window_breaker`), tests pass a list-driven fake.
Clock = Callable[[], float]

# Wall-clock instant, used only for the human-readable audit `timestamp`.
TimeSource = Callable[[], datetime]


class JwtClaims(BaseModel):
    """JWT payload embedded in agent tokens.

    `allowed_models` / `max_tokens` are informational: the YAML policy file is
    the authority on what a role may do, so the engine reads `roles` and the
    audit logger reads `sub`. They default rather than being required so that a
    hand-rolled token with just `sub`/`roles` still authenticates.
    """

    model_config = ConfigDict(populate_by_name=True, extra="allow")

    sub: str
    roles: list[str]
    allowed_models: list[str] = Field(default_factory=list, alias="allowedModels")
    max_tokens: int = Field(default=0, alias="maxTokens")
    data_boundary: str | None = Field(default=None, alias="dataBoundary")
    iat: int
    exp: int


class ChatMessage(BaseModel):
    """A single message in an OpenAI chat completion request."""

    model_config = ConfigDict(extra="allow")

    role: Literal["system", "user", "assistant", "tool"]
    content: str | None = None
    name: str | None = None
    tool_call_id: str | None = None


class ToolFunction(BaseModel):
    name: str

    model_config = ConfigDict(extra="allow")


class ChatTool(BaseModel):
    type: str
    function: ToolFunction

    model_config = ConfigDict(extra="allow")


class ChatCompletionRequest(BaseModel):
    """The subset of an OpenAI chat completion request we inspect.

    `extra="allow"` is the Python spelling of the TypeScript index signature:
    unknown fields (`temperature`, `stream`, …) survive inspection untouched
    and are forwarded upstream verbatim.
    """

    model_config = ConfigDict(extra="allow")

    model: str
    messages: list[ChatMessage]
    max_tokens: int | None = None
    tools: list[ChatTool] | None = None


class AuditEntry(BaseModel):
    """Single entry in the append-only audit log.

    Field order below *is* the on-disk key order, and the hash chain is
    computed over that serialisation — do not reorder.
    """

    model_config = ConfigDict(populate_by_name=True)

    id: str
    timestamp: str
    agent_id: str = Field(alias="agentId")
    action: Literal["forwarded", "blocked"]
    reason: str | None = None
    model: str
    token_count: int | None = Field(default=None, alias="tokenCount")
    policy_violations: list[str] = Field(alias="policyViolations")
    request_hash: str = Field(alias="requestHash")
    previous_hash: str = Field(alias="previousHash")
    entry_hash: str = Field(alias="entryHash")


@dataclass(frozen=True)
class PolicyResult:
    """Result of policy evaluation.

    `max_tokens` is the cap to forward when the request names none: the role's
    limit, so the limit always applies. `None` means nothing to add.
    """

    allowed: bool
    violations: list[str]
    max_tokens: int | None = None


@dataclass(frozen=True)
class FirewallVerdict:
    """Firewall verdict."""

    allowed: bool
    reason: str | None = None


@dataclass(frozen=True)
class PipelineResult:
    """Result returned by the request pipeline."""

    action: Literal["forwarded", "blocked"]
    status_code: int
    violations: list[str]
    reason: str | None = None
    # Set when the pipeline changed the request (it adds the role's `max_tokens`
    # to one that had none): this exact text is what must be forwarded.
    forward_body: str | None = None


@dataclass(frozen=True)
class PiiMatch:
    """One PII hit: which pattern fired, and the text it matched."""

    type: str
    value: str


class NamedPattern(BaseModel):
    """A named regular expression loaded from `policies.yml`.

    TypeScript declares this shape twice (`PiiPattern` in `types.ts`,
    `NamedPattern` in `heuristic-firewall.ts`); one model serves both here.
    """

    name: str
    regex: str


class PolicyRole(BaseModel):
    allowed_models: list[str]
    max_tokens: int
    tools: list[str]


class PiiPolicy(BaseModel):
    action: Literal["block", "redact", "warn"]
    patterns: list[NamedPattern]


class ContentSafetyPolicy(BaseModel):
    prompt_injection: bool
    blocked_command_patterns: list[NamedPattern] = Field(default_factory=list)
    blocked_attack_patterns: list[NamedPattern] = Field(default_factory=list)


class EuAiActPolicy(BaseModel):
    transparency_headers: bool
    log_retention_days: int


class InTransitEncryptionPolicy(BaseModel):
    action: Literal["block", "notify"]
    require_tls_upstream: bool
    require_tls_for_agent_connections: bool
    allow_insecure_loopback: bool


class AtRestEncryptionPolicy(BaseModel):
    action: Literal["block", "notify"]
    require_encrypted_audit_logs: bool


class EncryptionPolicy(BaseModel):
    in_transit: InTransitEncryptionPolicy
    at_rest: AtRestEncryptionPolicy


class RateLimitPolicy(BaseModel):
    window_ms: int
    max_requests: int


class PolicyFile(BaseModel):
    """The parsed `policies.yml`. Validated once, at startup."""

    version: str
    roles: dict[str, PolicyRole]
    pii: PiiPolicy
    content_safety: ContentSafetyPolicy
    eu_ai_act: EuAiActPolicy
    encryption: EncryptionPolicy | None = None
    rate_limit: RateLimitPolicy
