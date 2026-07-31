"""ch02 agent-console entry point — Python analogue of the TypeScript
`apps/agent-console` smoke app (`src/index.ts` + `src/environment-report.ts`).

Run:
    uv run python examples/ch02-environment/agent-console/src/main.py

Prints an environment-readiness report for the Python toolchain: interpreter
version, `uv` presence, the env vars this repo's examples read, and a short,
non-fatal Ollama connectivity probe. Always exits 0 — this is a report, not
a gate. A "MISSING" or "UNREACHABLE" line just means the corresponding
optional feature (a hosted-model key, a local Ollama daemon) isn't
configured on this machine; every example in this repo already falls back
to a deterministic offline mode without either.
"""

from __future__ import annotations

import os
import shutil
import sys
import urllib.request
from urllib.error import URLError

from environment_report import create_environment_report, render_environment_report

OLLAMA_PROBE_TIMEOUT = 0.5  # seconds - keep the CLI snappy when nothing is listening


def probe_ollama(host: str, timeout: float) -> bool:
    """Best-effort reachability check against Ollama's local `/api/tags`
    endpoint. Any failure (connection refused, DNS, timeout) means
    "unreachable" - never raises, never blocks the report for long.
    """
    url = host.rstrip("/") + "/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=timeout):
            return True
    except (URLError, OSError, ValueError):
        return False


def main() -> int:
    report = create_environment_report(
        env=os.environ,
        python_version=sys.version_info[:3],
        which=shutil.which,
        probe=probe_ollama,
        probe_timeout=OLLAMA_PROBE_TIMEOUT,
    )
    print(render_environment_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
