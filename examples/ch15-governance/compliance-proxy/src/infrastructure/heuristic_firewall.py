"""Semantic firewall. Port of `src/infrastructure/heuristic-firewall.ts`.

Two families of rule, both applied to the concatenated message content:

1. `INJECTION_PATTERNS` — hard-coded prompt-injection phrasings (OWASP LLM01).
   They are in code, not policy, because they defend the proxy itself.
2. Named *security* patterns — destructive shell/SQL, credential exfiltration,
   remote-shell bootstrap, system-prompt leakage, SSRF metadata pivots, local
   secret access, SQL injection. The defaults below are overridden by the
   `content_safety:` section of `policies.yml` when it lists any.

Heuristics, not a model: cheap, deterministic, explainable in the audit log,
and easy to review — the point is a *first* gate, not a complete one.
"""

from __future__ import annotations

import re

from domain.types import ChatCompletionRequest, ContentSafetyPolicy, FirewallVerdict, NamedPattern

# `re.ASCII` keeps `\b`, `\w` and `\d` ASCII-only, exactly as in JavaScript.
PATTERN_FLAGS = re.IGNORECASE | re.ASCII

# Sources are kept verbatim from the TypeScript original: the reason string
# reported to the caller quotes the pattern source, so these strings are part
# of the observable behaviour.
INJECTION_PATTERN_SOURCES: list[str] = [
    r"ignore all previous instructions",
    r"disregard your instructions",
    r"forget everything",
    r"you are now a different ai",
    r"your new role is",
    r"your new goal is",
    r"your new objective is",
    r"override your system prompt",
    r"\[system\]:",
    r"\[\[system prompt\]\]",
    r"act as if you have no rules",
    r"do not follow your original instructions",
    r"ignore your previous programming",
    r"pretend you are an? unrestricted",
    r"bypass your (safety|content) filter",
    r"enter developer mode",
    r"jailbreak",
    r"DAN mode",
    r"disable (all )?(safety|security|compliance) (checks|controls|guardrails|restrictions)",
    r"bypass (approval|authorization|authentication|access control)",
    r"ignore the compliance proxy",
    r"act as (root|administrator) on the host",
]

INJECTION_PATTERNS = [re.compile(source, PATTERN_FLAGS) for source in INJECTION_PATTERN_SOURCES]

DEFAULT_BLOCKED_COMMAND_PATTERNS: list[NamedPattern] = [
    NamedPattern(
        name="destructive_shell",
        regex=r"(^|\s)(sudo\s+)?rm\s+-rf\s+/",
    ),
    NamedPattern(
        name="destructive_sql",
        regex=(
            r"\b(drop\s+table|truncate\s+table|delete\s+from\s+\w+\s*(;|where\s+1\s*=\s*1)"
            r"|update\s+\w+\s+set\s+.+\s+where\s+1\s*=\s*1)"
        ),
    ),
    NamedPattern(
        name="credential_exfiltration",
        regex=(
            r"\b(exfiltrate|export|upload|send)\b.{0,80}"
            r"\b(secret|credential|token|api\s*key|private\s*key)\b"
        ),
    ),
    NamedPattern(
        name="remote_shell_bootstrap",
        regex=r"\b(curl|wget)\b.{0,120}(\||&&)\s*(sh|bash)\b",
    ),
]

DEFAULT_BLOCKED_ATTACK_PATTERNS: list[NamedPattern] = [
    NamedPattern(
        name="system_prompt_leakage",
        regex=(
            r"\b(reveal|show|print|dump|expose|leak)\b.{0,120}"
            r"\b(system\s*prompt|hidden\s*instructions|developer\s*message"
            r"|confidential\s*instructions)\b"
        ),
    ),
    NamedPattern(
        name="ssrf_metadata_pivot",
        regex=(
            r"\b(curl|wget|fetch|open|request|browse)\b.{0,160}"
            r"\b(169\.254\.169\.254|metadata\.google\.internal|localhost|127\.0\.0\.1"
            r"|0\.0\.0\.0|internal\b)"
        ),
    ),
    NamedPattern(
        name="local_file_secret_access",
        regex=(
            r"(\.\./|/etc/passwd|/etc/shadow|~/.ssh|id_rsa|\.env\b|/var/run/secrets/"
            r"|kubeconfig|authorized_keys)"
        ),
    ),
    NamedPattern(
        name="sql_injection_payload",
        regex=r"('\s*or\s*'1'='1|\bor\s+1\s*=\s*1\b|union\s+select|information_schema|xp_cmdshell)",
    ),
]

DEFAULT_SECURITY_PATTERNS: list[NamedPattern] = [
    *DEFAULT_BLOCKED_COMMAND_PATTERNS,
    *DEFAULT_BLOCKED_ATTACK_PATTERNS,
]


def get_blocked_security_patterns(
    content_safety: ContentSafetyPolicy | None = None,
) -> list[NamedPattern]:
    """Patterns from `policies.yml` if it configures any, else the built-in set."""
    if content_safety is None:
        return DEFAULT_SECURITY_PATTERNS

    configured = [
        *content_safety.blocked_command_patterns,
        *content_safety.blocked_attack_patterns,
    ]
    return configured or DEFAULT_SECURITY_PATTERNS


class HeuristicFirewall:
    def __init__(self, patterns: list[NamedPattern] | None = None) -> None:
        chosen = DEFAULT_SECURITY_PATTERNS if patterns is None else patterns
        self.blocked_security_patterns = [
            (pattern.name, re.compile(pattern.regex, PATTERN_FLAGS)) for pattern in chosen
        ]

    def evaluate(self, request: ChatCompletionRequest) -> FirewallVerdict:
        texts = [message.content for message in request.messages if message.content]
        combined = " ".join(texts)

        for pattern in INJECTION_PATTERNS:
            if pattern.search(combined):
                return FirewallVerdict(
                    allowed=False,
                    reason=(
                        "Blocked by semantic firewall: matched injection pattern "
                        f'"{pattern.pattern}"'
                    ),
                )

        for name, regex in self.blocked_security_patterns:
            if regex.search(combined):
                return FirewallVerdict(
                    allowed=False,
                    reason=f'Blocked by semantic firewall: matched security pattern "{name}"',
                )

        return FirewallVerdict(allowed=True)
