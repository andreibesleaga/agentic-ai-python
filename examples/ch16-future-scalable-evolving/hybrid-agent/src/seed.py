"""Seeds the MCP server's SQLite database with 50 synthetic orders.

Idempotent — re-running is a no-op once the table has rows. Uses the stdlib
`sqlite3` module, so there is nothing to install and nothing to compile.

Run it standalone with:
    uv run python examples/ch16-future-scalable-evolving/hybrid-agent/src/seed.py
"""

from __future__ import annotations

import os
import sqlite3
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

DB_FILENAME = "local.db"

FIXED_CUSTOMERS = (
    "00000000-0000-0000-0000-000000000001",
    "00000000-0000-0000-0000-000000000002",
    "00000000-0000-0000-0000-000000000003",
)

STATUSES = ("pending", "shipped", "delivered", "refunded")

ORDER_COUNT = 50

# A fixed date, not "today": the seeded rows must be byte-identical on every
# machine and every run.
FIRST_ORDER_DATE = datetime(2026, 1, 1, tzinfo=UTC)

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    status TEXT NOT NULL,
    total REAL NOT NULL,
    created_at TEXT NOT NULL
)
"""

INSERT_ORDER = (
    "INSERT INTO orders (id, customer_id, status, total, created_at) VALUES (?, ?, ?, ?, ?)"
)


def database_path(db_dir: Path) -> Path:
    """Where the database file lives for a given directory."""
    return db_dir / DB_FILENAME


def open_database(db_dir: Path) -> sqlite3.Connection:
    """Create ``db_dir`` if needed and open (or create) the database in it."""
    db_dir.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(database_path(db_dir))


def synthetic_order(index: int) -> tuple[str, str, str, float, str]:
    """The i-th synthetic order — a pure function of its index."""
    return (
        f"ord-{index:04d}",
        FIXED_CUSTOMERS[index % len(FIXED_CUSTOMERS)],
        STATUSES[index % len(STATUSES)],
        round(10 + index * 1.37, 2),
        (FIRST_ORDER_DATE + timedelta(days=index)).isoformat(),
    )


def seed_if_empty(conn: sqlite3.Connection) -> int:
    """Create the table and fill it once. Returns the number of rows inserted."""
    conn.execute(CREATE_TABLE)
    existing = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    if existing > 0:
        return 0

    conn.executemany(INSERT_ORDER, [synthetic_order(i) for i in range(ORDER_COUNT)])
    conn.commit()
    return ORDER_COUNT


def default_db_dir() -> Path:
    """`MCP_DB_DIR` if set, else the example's own `data/` directory."""
    configured = os.environ.get("MCP_DB_DIR")
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parent.parent / "data"


def main() -> int:
    db_dir = default_db_dir()
    conn = open_database(db_dir)
    try:
        inserted = seed_if_empty(conn)
    finally:
        conn.close()

    print(f"[seed] db={database_path(db_dir)} inserted={inserted}")
    if inserted == 0:
        print("[seed] already populated; nothing to do.")
    else:
        print("[seed] ok.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
