"""Puts this example's src/ on sys.path so tests can `import vendor`,
`import concierge`, `from llm import ...` without a packaging/install step,
plus the shared Vendor fixture every server test uses.

The fixture is the point of interest: the server binds **port 0** (the OS picks
a free one), the test reads the assigned port back off the socket, and readiness
is established by *polling the Agent Card* — never by sleeping. Teardown runs in
a `finally`, so the port is released on failing tests too.
"""

from __future__ import annotations

import sys
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from llm import InventoryFacts, template_summary  # noqa: E402 - needs the sys.path shim above
from vendor import VendorHandle, VendorOptions, start_vendor  # noqa: E402 - same

BEARER = "test-token"
READINESS_ATTEMPTS = 100


def offline_summarizer(facts: InventoryFacts) -> str:
    """The Vendor's LLM seam, pinned to its deterministic arm. Injected rather
    than monkeypatched: the summarizer is a constructor argument precisely so
    tests never have to reach into another module."""
    return template_summary(facts)


def wait_until_ready(base_url: str, attempts: int = READINESS_ATTEMPTS) -> None:
    """Poll the Agent Card until the socket answers. No sleep: the listening
    socket exists before `start_vendor` returns, so this is a formality that
    stays correct even if that ever stops being true."""
    for _ in range(attempts):
        try:
            with urllib.request.urlopen(f"{base_url}/.well-known/agent-card.json", timeout=5):
                return
        except (urllib.error.URLError, OSError):
            continue
    raise RuntimeError(f"Vendor at {base_url} never became ready")


@pytest.fixture
def vendor() -> Iterator[VendorHandle]:
    """A Vendor on an ephemeral port, torn down on both pass and fail paths."""
    handle = start_vendor(
        VendorOptions(port=0, bearer_token=BEARER, summarize=offline_summarizer)
    )
    try:
        wait_until_ready(handle.base_url)
        yield handle
    finally:
        handle.close()
