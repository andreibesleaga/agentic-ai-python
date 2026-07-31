"""Tests for main.py's wiring: the Ollama probe helper and the CLI entry
point's exit-code contract. `urllib.request.urlopen` is always monkeypatched
- no real socket is ever opened - so these stay deterministic and offline.
"""

from __future__ import annotations

from urllib.error import URLError

import main as main_module
import pytest


class _FakeResponse:
    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None


def test_probe_ollama_returns_true_when_reachable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        main_module.urllib.request, "urlopen", lambda *_args, **_kwargs: _FakeResponse()
    )

    assert main_module.probe_ollama("http://127.0.0.1:11434", 0.1) is True


def test_probe_ollama_returns_false_on_connection_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def _raise(*_args: object, **_kwargs: object) -> None:
        raise URLError("connection refused")

    monkeypatch.setattr(main_module.urllib.request, "urlopen", _raise)

    assert main_module.probe_ollama("http://127.0.0.1:11434", 0.1) is False


def test_probe_ollama_returns_false_on_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    def _raise(*_args: object, **_kwargs: object) -> None:
        raise TimeoutError("timed out")

    monkeypatch.setattr(main_module.urllib.request, "urlopen", _raise)

    assert main_module.probe_ollama("http://127.0.0.1:11434", 0.1) is False


def test_main_exits_zero_and_prints_the_report_keyless_offline(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(main_module, "probe_ollama", lambda _host, _timeout: False)

    exit_code = main_module.main()
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "Chapter 2 Practitioner Environment" in output
    assert "UNREACHABLE" in output
    assert "MISSING" in output
