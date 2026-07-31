"""The order store and the two tools ported from the MCP server: the hit path,
the miss path, and the eligibility rule (`delivered` refunds in full, anything
else does not).
"""

from __future__ import annotations

from orders import (
    ELIGIBLE_REASON,
    NOT_FOUND_REASON,
    ORDERS,
    Order,
    check_refund_eligibility,
    lookup_orders,
)

CUSTOM_FIXTURE = {
    7: Order(7, "CLT-777", "ACC-DOCK", "Universal Dock Station", "2025-03-03", 199.99, "delivered"),
}


def test_lookup_orders_hit_returns_only_that_client() -> None:
    found = lookup_orders("CLT-001")
    assert [order.id for order in found] == [1, 2, 15]
    assert {order.client_id for order in found} == {"CLT-001"}


def test_lookup_orders_is_sorted_oldest_first_so_the_last_one_is_the_latest() -> None:
    found = lookup_orders("CLT-001")
    assert [order.order_date for order in found] == sorted(o.order_date for o in found)
    assert found[-1].id == 15
    assert found[-1].product_name == "Fast Charger 65W"


def test_lookup_orders_miss_returns_an_empty_list() -> None:
    assert lookup_orders("CLT-999") == []


def test_lookup_orders_accepts_an_injected_fixture() -> None:
    assert lookup_orders("CLT-777", CUSTOM_FIXTURE)[0].sku == "ACC-DOCK"
    assert lookup_orders("CLT-001", CUSTOM_FIXTURE) == []


def test_delivered_order_is_eligible_for_a_full_refund() -> None:
    eligibility = check_refund_eligibility(15)
    assert eligibility.eligible is True
    assert eligibility.refund_amount == 49.99
    assert eligibility.reason == ELIGIBLE_REASON
    assert eligibility.product_name == "Fast Charger 65W"


def test_returned_order_is_not_eligible_and_says_why() -> None:
    eligibility = check_refund_eligibility(16)
    assert eligibility.eligible is False
    assert eligibility.refund_amount == 0.0
    assert eligibility.reason == "Order status 'returned' — not eligible"


def test_unknown_order_is_a_miss_not_a_crash() -> None:
    eligibility = check_refund_eligibility(9999)
    assert eligibility.eligible is False
    assert eligibility.reason == NOT_FOUND_REASON
    assert eligibility.product_name == ""


def test_fixture_matches_the_typescript_seed() -> None:
    assert len(ORDERS) == 16
    assert sum(1 for order in ORDERS.values() if order.status == "returned") == 1
    assert ORDERS[1].amount == 1299.99
    assert ORDERS[1].product_name == 'ProBook Laptop 15"'
