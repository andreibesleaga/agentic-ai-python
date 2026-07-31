"""The order store - the TypeScript original's SQLite database, shrunk to a dict.

The TypeScript version reaches its data through an MCP server (nine tools over
`better-sqlite3`, stdio transport). That is a Chapter 12 lesson, not a Chapter 1
one, so this port keeps only what the supervisor topology actually needs: the
`orders` table as a frozen fixture and the two tools the workers call against
it, ported from `mcp-server/server.ts`:

  - `lookup_order`            -> :func:`lookup_orders`
  - `check_refund_eligibility` -> :func:`check_refund_eligibility`

Same rows as `database/seed.sql` (denormalised: each order carries the SKU and
product name the SQL JOIN used to add), same eligibility rule, same reason
strings. Both functions are pure: the fixture is a default argument, so a test -
or a different chapter - can pass its own dict without patching anything.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

OrderStatus = Literal["ordered", "processing", "delivered", "returned"]

# The TypeScript rule, verbatim: only a delivered order refunds, and it refunds
# in full.
REFUNDABLE_STATUS: OrderStatus = "delivered"
ELIGIBLE_REASON = "Order delivered — eligible for full refund"
NOT_FOUND_REASON = "Order not found"


@dataclass(frozen=True)
class Order:
    id: int
    client_id: str
    sku: str
    product_name: str
    order_date: str
    amount: float
    status: OrderStatus


@dataclass(frozen=True)
class RefundEligibility:
    """The `check_refund_eligibility` tool's return contract, field for field."""

    order_id: int
    eligible: bool
    refund_amount: float
    reason: str
    product_name: str


_SEED = (
    Order(1, "CLT-001", "LAP-PRO-15", 'ProBook Laptop 15"', "2025-01-15", 1299.99, "delivered"),
    Order(2, "CLT-001", "ACC-KBRD", "Wireless Keyboard", "2025-03-20", 149.99, "delivered"),
    Order(3, "CLT-002", "PHN-PRO-MAX", "SmartPhone Pro Max", "2024-06-10", 1199.99, "delivered"),
    Order(4, "CLT-002", "ACC-HDPH", "Noise-Cancel Headphones", "2025-02-01", 299.99, "delivered"),
    Order(5, "CLT-003", "TAB-PRO-12", 'ProTab 12"', "2024-11-01", 899.99, "delivered"),
    Order(6, "CLT-003", "LAP-AIR-13", 'AirBook Laptop 13"', "2025-05-15", 999.99, "delivered"),
    Order(7, "CLT-004", "LAP-GAM-17", 'GameBook 17"', "2025-08-20", 1899.99, "delivered"),
    Order(8, "CLT-005", "PHN-PRO", "SmartPhone Pro", "2024-03-01", 999.99, "delivered"),
    Order(9, "CLT-005", "TAB-AIR-10", 'AirTab 10"', "2025-09-10", 599.99, "delivered"),
    Order(10, "CLT-006", "LAP-STU-14", 'StudentBook 14"', "2025-07-01", 699.99, "delivered"),
    Order(11, "CLT-007", "PHN-FOLD", "SmartPhone Fold", "2025-11-15", 1799.99, "delivered"),
    Order(12, "CLT-008", "PHN-LITE", "SmartPhone Lite", "2025-04-01", 499.99, "delivered"),
    Order(13, "CLT-009", "TAB-MINI-8", 'MiniTab 8"', "2025-06-20", 399.99, "delivered"),
    Order(14, "CLT-010", "TAB-PRO-15", 'ProTab 15" XL', "2025-01-10", 1199.99, "delivered"),
    Order(15, "CLT-001", "ACC-CHRG", "Fast Charger 65W", "2025-12-01", 49.99, "delivered"),
    Order(16, "CLT-002", "ACC-CASE-P", "Phone Case Pro", "2025-10-05", 39.99, "returned"),
)

ORDERS: dict[int, Order] = {order.id: order for order in _SEED}


def lookup_orders(client_id: str, orders: dict[int, Order] = ORDERS) -> list[Order]:
    """The `lookup_order` tool: every order for a client, oldest first.

    Sorting by `(order_date, id)` rather than insertion order is what lets a
    worker say "your most recent order" as `result[-1]` without a clock.
    """
    found = [order for order in orders.values() if order.client_id == client_id]
    return sorted(found, key=lambda order: (order.order_date, order.id))


def check_refund_eligibility(
    order_id: int, orders: dict[int, Order] = ORDERS
) -> RefundEligibility:
    """The `check_refund_eligibility` tool: is this order refundable, and for how much."""
    order = orders.get(order_id)
    if order is None:
        return RefundEligibility(order_id, False, 0.0, NOT_FOUND_REASON, "")

    eligible = order.status == REFUNDABLE_STATUS
    return RefundEligibility(
        order_id=order_id,
        eligible=eligible,
        refund_amount=order.amount if eligible else 0.0,
        reason=ELIGIBLE_REASON if eligible else f"Order status '{order.status}' — not eligible",
        product_name=order.product_name,
    )
