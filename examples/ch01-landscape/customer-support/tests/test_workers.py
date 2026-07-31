"""The three specialists: their tool calls, their decisions, and the rule that
the model may re-word a reply but may never change one.

Translated from the TypeScript `billing.workflow.test.ts` (refund + approval
gate), `hardware.workflow.test.ts` and `faq.workflow.test.ts`, whose mocked MCP
tools are replaced here by the in-memory fixture.
"""

from __future__ import annotations

from llm import OfflineLlm
from orders import lookup_orders
from workers import (
    NO_DEVICE_TEXT,
    NO_ORDERS_TEXT,
    TECHNICIAN_SLOTS,
    WARRANTY_COVERAGE,
    BillingWorker,
    TechnicalWorker,
    TriageWorker,
    WorkerRequest,
    identify_device,
    recommended_action,
)

REFUND = WorkerRequest("CLT-001", "I want a refund for my last order")
RETURNED = WorkerRequest("CLT-002", "I want a refund for my last order")
UNKNOWN = WorkerRequest("CLT-999", "I want a refund for my last order")
CRACKED = WorkerRequest("CLT-001", "My laptop screen is cracked")


class FakeLlm:
    """A scripted stand-in for the provider: pops one canned answer per call,
    then behaves like the offline seam (`None`)."""

    live = True

    def __init__(self, *answers: str | None) -> None:
        self.answers = list(answers)
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> str | None:
        self.calls.append((system, user))
        return self.answers.pop(0) if self.answers else None


class BoomLlm:
    """A provider whose every call fails. `complete()` returning `None` is what
    `OpenRouterLlm` does with the exception, so this is that state, not a mock
    of it."""

    live = True

    def complete(self, system: str, user: str) -> str | None:
        return None


# --- billing ---------------------------------------------------------------


def test_billing_calls_both_tools_and_holds_the_refund_for_a_human() -> None:
    reply = BillingWorker(OfflineLlm()).handle(REFUND)

    assert [call.name for call in reply.tool_calls] == [
        "lookup_orders",
        "check_refund_eligibility",
    ]
    assert reply.tool_calls[0].arguments == {"client_id": "CLT-001"}
    assert reply.tool_calls[1].arguments == {"order_id": 15}
    assert reply.text == "Your refund of $49.99 for order #15 is pending manager approval."
    assert reply.requires_human_approval is True
    assert reply.actions_taken == (
        "Identified order #15",
        "Eligibility: Yes",
        "Pending manager approval",
    )


def test_billing_refuses_an_ineligible_order_and_states_the_reason() -> None:
    reply = BillingWorker(OfflineLlm()).handle(RETURNED)

    assert reply.text == (
        "Unfortunately, your order #16 is not eligible for a refund: "
        "Order status 'returned' — not eligible"
    )
    assert reply.requires_human_approval is False
    assert reply.actions_taken == ("Identified order #16", "Eligibility: No")


def test_billing_tool_miss_stops_after_one_lookup() -> None:
    reply = BillingWorker(OfflineLlm()).handle(UNKNOWN)

    assert [call.name for call in reply.tool_calls] == ["lookup_orders"]
    assert reply.tool_calls[0].result == "0 order(s)"
    assert reply.text == NO_ORDERS_TEXT
    assert reply.requires_human_approval is False


def test_billing_prompts_the_model_with_the_tool_results_not_the_decision() -> None:
    llm = FakeLlm("Your $49.99 refund is with a manager now.")
    reply = BillingWorker(llm).handle(REFUND)

    system, facts = llm.calls[0]
    assert system == BillingWorker.system_prompt
    assert 'Customer message: "I want a refund for my last order"' in facts
    assert "Order #15 (Fast Charger 65W), $49.99, status 'delivered'." in facts
    assert "Refund eligibility: Order delivered — eligible for full refund." in facts
    # The model re-words the reply; it does not get to change the outcome.
    assert reply.text == "Your $49.99 refund is with a manager now."
    assert reply.requires_human_approval is True
    assert reply.actions_taken[1] == "Eligibility: Yes"


def test_a_failing_provider_yields_exactly_the_offline_reply() -> None:
    assert BillingWorker(BoomLlm()).handle(REFUND) == BillingWorker(OfflineLlm()).handle(REFUND)


def test_billing_reads_the_fixture_it_is_given() -> None:
    reply = BillingWorker(OfflineLlm(), {}).handle(REFUND)
    assert reply.text == NO_ORDERS_TEXT


# --- technical -------------------------------------------------------------


def test_technical_names_the_device_and_offers_the_first_slot() -> None:
    reply = TechnicalWorker(OfflineLlm()).handle(CRACKED)

    assert [call.name for call in reply.tool_calls] == ["lookup_orders"]
    assert reply.text == (
        'I\'ve logged a replace for your ProBook Laptop 15" (order #1). '
        f"Our earliest technician slot is {TECHNICIAN_SLOTS[0]} — tell me a day and I'll book it."
    )
    assert reply.actions_taken == (
        "Identified device: LAP-PRO-15",
        "Diagnosed: replace",
        f"Offered slot {TECHNICIAN_SLOTS[0]}",
    )
    assert reply.requires_human_approval is False


def test_technical_identifies_the_product_the_customer_named() -> None:
    """"my laptop" must not resolve to the customer's newest purchase (a
    charger) - the TypeScript worker extracts a device SKU for the same reason."""
    laptop = TechnicalWorker(OfflineLlm()).handle(CRACKED)
    charger = TechnicalWorker(OfflineLlm()).handle(
        WorkerRequest("CLT-001", "my ACC-CHRG charger stopped working")
    )
    unnamed = TechnicalWorker(OfflineLlm()).handle(WorkerRequest("CLT-001", "it is broken"))

    assert laptop.actions_taken[0] == "Identified device: LAP-PRO-15"
    assert charger.actions_taken[0] == "Identified device: ACC-CHRG"
    assert unnamed.actions_taken[0] == "Identified device: ACC-CHRG"  # newest order


def test_identify_device_prefers_the_newest_purchase_on_a_tie() -> None:
    owned = lookup_orders("CLT-001")
    assert identify_device("nothing mentioned here", owned).id == owned[-1].id


def test_technical_tool_miss_is_a_polite_dead_end() -> None:
    reply = TechnicalWorker(OfflineLlm()).handle(WorkerRequest("CLT-999", "my screen is cracked"))

    assert reply.text == NO_DEVICE_TEXT
    assert reply.actions_taken == ("No device on file",)


def test_recommended_action_rule() -> None:
    assert recommended_action("My laptop screen is cracked") == "replace"
    assert recommended_action("It WON'T TURN ON any more") == "replace"
    assert recommended_action("the battery drains in an hour") == "repair"


# --- triage ----------------------------------------------------------------


def test_triage_answers_from_the_coverage_table_without_tools() -> None:
    reply = TriageWorker(OfflineLlm()).handle(WorkerRequest("CLT-001", "what does premium cover?"))

    assert reply.tool_calls == ()
    for tier, coverage in WARRANTY_COVERAGE.items():
        assert f"{tier} — {coverage}" in reply.text
    assert reply.actions_taken == ("Answered from the coverage table",)
    assert reply.requires_human_approval is False


def test_every_worker_reply_is_attributed_to_its_specialist() -> None:
    llm = OfflineLlm()
    workers = (BillingWorker(llm), TechnicalWorker(llm), TriageWorker(llm))
    for worker in workers:
        assert worker.handle(REFUND).agent_name == worker.name
