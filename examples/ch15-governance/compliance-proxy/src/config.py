"""Validated environment configuration. Port of `src/config.ts` (zod → pydantic).

Read **once**, at the entry point, and passed down: nothing deeper in the stack
ever touches `os.environ`. `load_config` takes the environment as an argument
precisely so tests can hand it a plain dict.

Environment variable names are unchanged from the TypeScript original; the
Python attribute names are snake_case (`UPSTREAM_URL` → `upstream_url`).
"""

from __future__ import annotations

from pydantic import BaseModel, Field, ValidationError, model_validator

DEFAULT_PORT = 8080
DEFAULT_UPSTREAM_URL = "https://api.openai.com"
DEFAULT_POLICY_FILE = "./policies.yml"
DEFAULT_AUDIT_LOG_FILE = "./audit.jsonl"
DEFAULT_CIRCUIT_BREAKER_THRESHOLD = 10
DEFAULT_CIRCUIT_BREAKER_WINDOW_MS = 60_000
DEFAULT_RATE_LIMIT_MAX = 60
DEFAULT_RATE_LIMIT_WINDOW_MS = 60_000

TLS_PAIR_MESSAGE = "TLS_KEY_FILE and TLS_CERT_FILE must be set together"

# Accepted spellings of "yes" for the two attestation flags. The TypeScript
# original uses `z.coerce.boolean()`, which follows JavaScript truthiness and so
# reads the string "false" as *true*; that footgun is not reproduced here.
TRUE_VALUES = frozenset({"1", "true", "yes", "on"})


class Config(BaseModel):
    port: int = Field(default=DEFAULT_PORT, ge=1)
    upstream_url: str = DEFAULT_UPSTREAM_URL
    upstream_api_key: str = Field(min_length=1)
    jwt_secret: str = Field(min_length=1)
    policy_file: str = DEFAULT_POLICY_FILE
    audit_log_file: str = DEFAULT_AUDIT_LOG_FILE
    agent_tls_terminated: bool = False
    audit_log_encrypted_at_rest: bool = False
    tls_key_file: str | None = None
    tls_cert_file: str | None = None
    circuit_breaker_threshold: int = Field(default=DEFAULT_CIRCUIT_BREAKER_THRESHOLD, ge=1)
    circuit_breaker_window_ms: int = Field(default=DEFAULT_CIRCUIT_BREAKER_WINDOW_MS, ge=1000)
    rate_limit_max: int = Field(default=DEFAULT_RATE_LIMIT_MAX, ge=1)
    rate_limit_window_ms: int = Field(default=DEFAULT_RATE_LIMIT_WINDOW_MS, ge=1000)

    @model_validator(mode="after")
    def _tls_files_come_in_pairs(self) -> Config:
        if bool(self.tls_key_file) != bool(self.tls_cert_file):
            raise ValueError(TLS_PAIR_MESSAGE)
        return self


def has_direct_tls_listener(config: Config) -> bool:
    """True when the proxy terminates TLS itself instead of behind a reverse proxy."""
    return bool(config.tls_key_file and config.tls_cert_file)


def load_config(env: dict[str, str | None]) -> Config:
    """Build a `Config` from an environment mapping.

    An unset variable and an empty one mean the same thing — fall back to the
    default — because `.env.example` in this repo ships every key with an empty
    value.

    Raises `pydantic.ValidationError` when a required value is missing or a
    numeric bound is violated.
    """
    supplied = {
        "port": _optional_int(env, "PORT"),
        "upstream_url": _optional(env, "UPSTREAM_URL"),
        "upstream_api_key": _optional(env, "UPSTREAM_API_KEY"),
        "jwt_secret": _optional(env, "JWT_SECRET"),
        "policy_file": _optional(env, "POLICY_FILE"),
        "audit_log_file": _optional(env, "AUDIT_LOG_FILE"),
        "agent_tls_terminated": _optional_bool(env, "AGENT_TLS_TERMINATED"),
        "audit_log_encrypted_at_rest": _optional_bool(env, "AUDIT_LOG_ENCRYPTED_AT_REST"),
        "tls_key_file": _optional(env, "TLS_KEY_FILE"),
        "tls_cert_file": _optional(env, "TLS_CERT_FILE"),
        "circuit_breaker_threshold": _optional_int(env, "CIRCUIT_BREAKER_THRESHOLD"),
        "circuit_breaker_window_ms": _optional_int(env, "CIRCUIT_BREAKER_WINDOW_MS"),
        "rate_limit_max": _optional_int(env, "RATE_LIMIT_MAX"),
        "rate_limit_window_ms": _optional_int(env, "RATE_LIMIT_WINDOW_MS"),
    }
    return Config(**{key: value for key, value in supplied.items() if value is not None})


def _optional(env: dict[str, str | None], name: str) -> str | None:
    value = env.get(name)
    if value is None or value.strip() == "":
        return None
    return value


def _optional_int(env: dict[str, str | None], name: str) -> int | None:
    value = _optional(env, name)
    if value is None:
        return None
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {value!r}") from exc


def _optional_bool(env: dict[str, str | None], name: str) -> bool | None:
    value = _optional(env, name)
    if value is None:
        return None
    return value.strip().lower() in TRUE_VALUES


__all__ = [
    "Config",
    "ValidationError",
    "has_direct_tls_listener",
    "load_config",
]
