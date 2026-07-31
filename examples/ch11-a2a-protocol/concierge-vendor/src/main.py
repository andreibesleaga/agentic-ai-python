"""One-command demo: boot the Vendor, run the Concierge against it, shut down.

The TypeScript original ships two long-running scripts (`npm run vendor`, then
`npm run concierge` in a second terminal) — `src/vendor.py` and
`src/concierge.py` are those two, unchanged in behaviour. This module is the
repo-standard single entry point that wires them together in one process so a
reader can see the whole A2A round trip with one command and no key:

    uv run python examples/ch11-a2a-protocol/concierge-vendor/src/main.py SKU-42

It is deliberately thin — it reads configuration, starts the server, calls the
client, and exits. Every decision worth testing lives in the two modules below
it.
"""

from __future__ import annotations

import sys

from concierge import DEFAULT_PRODUCT_ID, ConciergeOptions, run_concierge
from vendor import AGENT_CARD_PATH, options_from_env, start_vendor

# Port 0 = "any free port": the demo never collides with a Vendor you already
# have running on 8080, and never needs one. Set VENDOR_PORT to pin it.
EPHEMERAL_PORT = 0


def main(argv: list[str]) -> int:
    product_id = argv[1] if len(argv) > 1 else DEFAULT_PRODUCT_ID
    options = options_from_env(default_port=EPHEMERAL_PORT)

    handle = start_vendor(options)
    try:
        print(f"Vendor agent listening on {handle.base_url}")
        print(f"Agent Card: {handle.base_url}{AGENT_CARD_PATH}\n")
        result = run_concierge(
            ConciergeOptions(
                base_url=handle.base_url,
                bearer=options.bearer_token,
                product_id=product_id,
            )
        )
    finally:
        handle.close()

    print(f"\nDone. Task {result.task_id} reached terminal state.")
    print(f"Observed states: {' → '.join(result.observed_states)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
