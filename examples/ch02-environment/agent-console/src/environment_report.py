"""Pure environment-readiness report: builds an ordered list of checks
(interpreter version, toolchain presence, expected env vars, an optional
Ollama connectivity probe) and renders them as a readable summary.

Ported from the TypeScript original's `apps/agent-console/src/environment-
report.ts`, but reshaped around this port's actual teaching point. The TS
workspace is a pnpm + Turborepo monorepo, so its "is this machine ready"
checks live in shell (`scripts/check-prereqs.sh`: Node major version, `pnpm
--version`, `docker info`) while `environment-report.ts` just renders the
already-resolved local-model defaults. This Python port has no workspace to
shell out to, so both halves collapse into one module: the same kind of
checks (interpreter version floor, toolchain binary presence, env var
resolution, local-model reachability) expressed as one pure function.

Every check is a pure function of its inputs — the caller injects the
environment mapping, the interpreter version, a `which`-style lookup, and
the connectivity probe — so the report is fully deterministic in tests and
never touches the real environment or network unless `main.py` wires it up
that way.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum

PYTHON_FLOOR = (3, 11)

# Same local-first defaults as the TypeScript original's Continue config /
# docker-compose.yml (qwen2.5-coder served by Ollama).
DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"
DEFAULT_CHAT_MODEL = "qwen2.5-coder:7b"
DEFAULT_AUTOCOMPLETE_MODEL = "qwen2.5-coder:1.5b"

# Env vars with a sane default: always resolvable, so these are never
# reported MISSING — only whether the machine overrode the default.
_CONFIG_ENV_VARS: tuple[tuple[str, str], ...] = (
    ("OLLAMA_HOST", DEFAULT_OLLAMA_HOST),
    ("DEFAULT_CHAT_MODEL", DEFAULT_CHAT_MODEL),
    ("DEFAULT_AUTOCOMPLETE_MODEL", DEFAULT_AUTOCOMPLETE_MODEL),
)

# Optional secrets: presence is reported, the value itself is never echoed.
# Matches the TS `.env.example` — this workspace has no required API key.
_SECRET_ENV_VARS: tuple[str, ...] = ("OPENAI_API_KEY", "OPENROUTER_API_KEY")


class Status(StrEnum):
    OK = "OK"
    MISSING = "MISSING"
    TOO_OLD = "TOO OLD"
    UNREACHABLE = "UNREACHABLE"
    SKIPPED = "SKIPPED"


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: Status
    detail: str


@dataclass(frozen=True)
class EnvironmentReport:
    checks: list[CheckResult]
    ollama_host: str
    chat_model: str
    autocomplete_model: str
    next_steps: list[str] = field(default_factory=list)


Which = Callable[[str], "str | None"]
Probe = Callable[[str, float], bool]


def _check_python_version(python_version: tuple[int, int, int]) -> CheckResult:
    rendered = ".".join(str(part) for part in python_version)
    if python_version[:2] < PYTHON_FLOOR:
        floor = ".".join(str(part) for part in PYTHON_FLOOR)
        return CheckResult("python-version", Status.TOO_OLD, f"{rendered} (need >= {floor})")
    return CheckResult("python-version", Status.OK, rendered)


def _check_uv(which: Which) -> CheckResult:
    path = which("uv")
    if path is None:
        return CheckResult("uv", Status.MISSING, "install: https://docs.astral.sh/uv/")
    return CheckResult("uv", Status.OK, path)


def _check_config_var(env: Mapping[str, str], name: str, default: str) -> CheckResult:
    value = env.get(name, "").strip()
    if value:
        return CheckResult(name, Status.OK, value)
    return CheckResult(name, Status.OK, f"not set, using default: {default}")


def _check_secret_var(env: Mapping[str, str], name: str) -> CheckResult:
    value = env.get(name, "").strip()
    if value:
        return CheckResult(name, Status.OK, "set (value redacted)")
    return CheckResult(name, Status.MISSING, "not set - optional, offline fallback used")


def _check_ollama(ollama_host: str, probe: Probe | None, timeout: float) -> CheckResult:
    if probe is None:
        return CheckResult("ollama-connectivity", Status.SKIPPED, "no probe supplied")
    try:
        reachable = probe(ollama_host, timeout)
    except Exception as exc:  # a probe failure is data, never a crash
        return CheckResult("ollama-connectivity", Status.UNREACHABLE, f"{ollama_host} ({exc})")
    if reachable:
        return CheckResult("ollama-connectivity", Status.OK, ollama_host)
    return CheckResult("ollama-connectivity", Status.UNREACHABLE, ollama_host)


def create_environment_report(
    env: Mapping[str, str] | None = None,
    python_version: tuple[int, int, int] = (3, 11, 0),
    which: Which = lambda _name: None,
    probe: Probe | None = None,
    probe_timeout: float = 0.5,
) -> EnvironmentReport:
    """Build the report. A pure function of its inputs — no env/network
    access happens here; `main.py` supplies the real `os.environ`,
    `sys.version_info`, `shutil.which`, and connectivity probe.
    """
    env = env or {}

    checks = [_check_python_version(python_version), _check_uv(which)]
    checks.extend(_check_config_var(env, name, default) for name, default in _CONFIG_ENV_VARS)
    checks.extend(_check_secret_var(env, name) for name in _SECRET_ENV_VARS)

    ollama_host = env.get("OLLAMA_HOST", "").strip() or DEFAULT_OLLAMA_HOST
    checks.append(_check_ollama(ollama_host, probe, probe_timeout))

    chat_model = env.get("DEFAULT_CHAT_MODEL", "").strip() or DEFAULT_CHAT_MODEL
    autocomplete_model = (
        env.get("DEFAULT_AUTOCOMPLETE_MODEL", "").strip() or DEFAULT_AUTOCOMPLETE_MODEL
    )

    return EnvironmentReport(
        checks=checks,
        ollama_host=ollama_host,
        chat_model=chat_model,
        autocomplete_model=autocomplete_model,
        next_steps=[
            "Run uv run pytest before editing later chapter examples.",
            "Start Ollama locally (native install or docker compose up -d ollama "
            "in the TypeScript workspace) for a local-first model loop.",
            "Set OPENAI_API_KEY or OPENROUTER_API_KEY only if you want a hosted-model fallback.",
        ],
    )


def render_environment_report(report: EnvironmentReport) -> str:
    lines = ["Chapter 2 Practitioner Environment (Python)", ""]
    width = max(len(check.name) for check in report.checks)
    for check in report.checks:
        lines.append(f"{check.name.ljust(width)}  {check.status.value:<11} {check.detail}")
    lines.append("")
    lines.append(f"Ollama host: {report.ollama_host}")
    lines.append(f"Chat model: {report.chat_model}")
    lines.append(f"Autocomplete model: {report.autocomplete_model}")
    lines.append("Next steps:")
    lines.extend(f"  {index}. {step}" for index, step in enumerate(report.next_steps, start=1))
    return "\n".join(lines)
