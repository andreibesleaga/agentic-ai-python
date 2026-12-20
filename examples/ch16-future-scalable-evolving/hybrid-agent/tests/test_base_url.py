"""The OpenRouter base URL is read from OPENROUTER_BASE_URL; the default is unchanged.

Offline: building the client opens no connection.
"""

from __future__ import annotations

import pytest
from llm import OPENROUTER_BASE_URL, OpenRouterLlm, openrouter_base_url


def _base_url(llm: OpenRouterLlm) -> str:
    return str(llm._client.base_url).rstrip("/")


def test_default_base_url_is_openrouter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENROUTER_BASE_URL", raising=False)
    assert OPENROUTER_BASE_URL == "https://openrouter.ai/api/v1"
    assert _base_url(OpenRouterLlm("k", "m")) == "https://openrouter.ai/api/v1"


def test_base_url_is_read_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_BASE_URL", "http://localhost:11434/v1")
    assert _base_url(OpenRouterLlm("k", "m")) == "http://localhost:11434/v1"


def test_an_empty_base_url_falls_back_to_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_BASE_URL", "")
    assert _base_url(OpenRouterLlm("k", "m")) == "https://openrouter.ai/api/v1"


@pytest.mark.parametrize("url", ["https://gateway.example.org/v1", "http://127.0.0.1:11434/v1"])
def test_https_and_local_http_are_accepted(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    monkeypatch.setenv("OPENROUTER_BASE_URL", url)
    assert openrouter_base_url() == url


@pytest.mark.parametrize("url", ["http://gateway.example.org/v1", "ftp://localhost/v1"])
def test_other_addresses_are_refused(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    monkeypatch.setenv("OPENROUTER_BASE_URL", url)
    with pytest.raises(ValueError, match="https, or http to localhost only") as err:
        openrouter_base_url()
    assert url not in str(err.value)
