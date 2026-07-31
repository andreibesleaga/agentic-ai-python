"""Tests for environment_report.py - ported from the TypeScript original's
`environment-report.test.ts`, extended for the checks this port adds in
place of the TS shell script (`scripts/check-prereqs.sh`). Every case
injects its environment/version/which/probe inputs; none of these tests
read the real machine, so they are identical on every developer's laptop
and in CI.
"""

from __future__ import annotations

from environment_report import (
    DEFAULT_AUTOCOMPLETE_MODEL,
    DEFAULT_CHAT_MODEL,
    DEFAULT_OLLAMA_HOST,
    CheckResult,
    EnvironmentReport,
    Status,
    create_environment_report,
    render_environment_report,
)


def _check(report: EnvironmentReport, name: str) -> CheckResult:
    return next(c for c in report.checks if c.name == name)


# --- ported from environment-report.test.ts -------------------------------


def test_uses_the_documented_local_first_defaults() -> None:
    report = create_environment_report()

    assert report.ollama_host == DEFAULT_OLLAMA_HOST
    assert report.chat_model == DEFAULT_CHAT_MODEL
    assert report.autocomplete_model == DEFAULT_AUTOCOMPLETE_MODEL


def test_renders_a_readable_summary_for_the_demo_app() -> None:
    report = create_environment_report(python_version=(3, 11, 0))
    output = render_environment_report(report)

    assert "Chapter 2 Practitioner Environment" in output
    assert "python-version" in output
    assert "3.11.0" in output
    assert "Next steps:" in output


# --- Python-toolchain checks (no TS equivalent; interpreter/uv replace ----
# --- the TS node-version / pnpm shell checks) ------------------------------


def test_python_version_below_floor_is_reported_too_old() -> None:
    report = create_environment_report(python_version=(3, 9, 0))

    check = _check(report, "python-version")
    assert check.status is Status.TOO_OLD
    assert "3.9.0" in check.detail


def test_python_version_at_floor_is_ok() -> None:
    report = create_environment_report(python_version=(3, 11, 0))

    check = _check(report, "python-version")
    assert check.status is Status.OK


def test_uv_missing_is_reported() -> None:
    report = create_environment_report(which=lambda _name: None)

    check = _check(report, "uv")
    assert check.status is Status.MISSING


def test_uv_present_is_reported_with_its_path() -> None:
    report = create_environment_report(which=lambda _name: "/usr/local/bin/uv")

    check = _check(report, "uv")
    assert check.status is Status.OK
    assert check.detail == "/usr/local/bin/uv"


# --- env var table -----------------------------------------------------


def test_config_env_var_falls_back_to_its_default_when_unset() -> None:
    report = create_environment_report(env={})

    check = _check(report, "OLLAMA_HOST")
    assert check.status is Status.OK
    assert DEFAULT_OLLAMA_HOST in check.detail


def test_config_env_var_reports_the_overridden_value() -> None:
    report = create_environment_report(env={"OLLAMA_HOST": "http://example.internal:11434"})

    check = _check(report, "OLLAMA_HOST")
    assert check.detail == "http://example.internal:11434"
    assert report.ollama_host == "http://example.internal:11434"


def test_secret_env_var_missing_is_reported_without_failing_the_run() -> None:
    report = create_environment_report(env={})

    check = _check(report, "OPENAI_API_KEY")
    assert check.status is Status.MISSING
    assert "optional" in check.detail


def test_secret_env_var_present_is_never_echoed() -> None:
    report = create_environment_report(env={"OPENROUTER_API_KEY": "sk-or-super-secret"})

    check = _check(report, "OPENROUTER_API_KEY")
    assert check.status is Status.OK
    assert "sk-or-super-secret" not in check.detail


# --- optional Ollama connectivity probe --------------------------------


def test_ollama_probe_reachable() -> None:
    report = create_environment_report(probe=lambda _host, _timeout: True)

    check = _check(report, "ollama-connectivity")
    assert check.status is Status.OK


def test_ollama_probe_unreachable() -> None:
    report = create_environment_report(probe=lambda _host, _timeout: False)

    check = _check(report, "ollama-connectivity")
    assert check.status is Status.UNREACHABLE


def test_ollama_probe_skipped_when_no_probe_is_supplied() -> None:
    report = create_environment_report()

    check = _check(report, "ollama-connectivity")
    assert check.status is Status.SKIPPED


def test_ollama_probe_exception_is_reported_as_unreachable_never_raises() -> None:
    def _boom(_host: str, _timeout: float) -> bool:
        raise TimeoutError("connection timed out")

    report = create_environment_report(probe=_boom)

    check = _check(report, "ollama-connectivity")
    assert check.status is Status.UNREACHABLE


def test_full_report_exposes_every_expected_check_name() -> None:
    report = create_environment_report(
        env={}, which=lambda _n: None, probe=lambda _h, _t: False
    )
    names = {check.name for check in report.checks}

    assert names == {
        "python-version",
        "uv",
        "OLLAMA_HOST",
        "DEFAULT_CHAT_MODEL",
        "DEFAULT_AUTOCOMPLETE_MODEL",
        "OPENAI_API_KEY",
        "OPENROUTER_API_KEY",
        "ollama-connectivity",
    }
