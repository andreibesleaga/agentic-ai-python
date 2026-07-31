"""The three worker agents the supervisor delegates to.

A worker here is the smallest honest thing an "agent" can be: a name, a system
prompt, an optional tool, and a `handle()` that turns one customer message into
one reply. No framework, no graph, no base class - just three plain classes that
happen to satisfy the same :class:`Worker` protocol, which is all the supervisor
needs to dispatch to them.

The division of labour inside `handle()` is the pattern worth copying:

  1. **facts come from tools** - `lookup_orders`, `check_refund_eligibility`;
  2. **decisions come from code** - eligibility, recommended action, whether a
     human has to approve;
  3. **only the wording comes from the model**, via :func:`phrase`, and if the
     model is absent or fails, the templated wording is used instead.

So the offline run and the live run take the same decisions and the same tool
calls; only the prose differs. That is what makes an end-to-end transcript
assertable in a keyless test.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from llm import SupportLlm
from orders import ORDERS, Order, RefundEligibility, check_refund_eligibility, lookup_orders
from routing import Domain

# The technician slots from the TypeScript `get_available_slots` MCP tool.
TECHNICIAN_SLOTS = ("09:00-11:00", "11:00-13:00", "14:00-16:00", "16:00-18:00")

# Words that make the hardware diagnosis a replacement rather than a repair.
# (The TypeScript worker asks the model for `recommendedAction`; offline this
# has to be a rule, and a rule a reader can check beats a plausible guess.)
REPLACEMENT_TERMS = ("cracked", "shattered", "broken", "replace", "won't turn on")

# The warranty coverage blurbs, verbatim from `entities/warranty.ts`.
WARRANTY_COVERAGE = {
    "basic": "Manufacturing defects only, parts replacement",
    "extended": "Parts and labor coverage, excluding accidental damage",
    "premium": "Full coverage: parts, labor, accidental damage, and shipping",
}

NO_ORDERS_TEXT = (
    "I couldn't find any orders on your account. "
    "Please contact us with your purchase receipt for assistance."
)


@dataclass(frozen=True)
class ToolCall:
    """One tool invocation, kept in the reply so the transcript can show it."""

    name: str
    arguments: dict[str, object]
    result: str

    def signature(self) -> str:
        return f"{self.name}({', '.join(f'{k}={v!r}' for k, v in self.arguments.items())})"


@dataclass(frozen=True)
class WorkerRequest:
    client_id: str
    message: str


@dataclass(frozen=True)
class WorkerReply:
    """What a specialist hands back to the supervisor."""

    agent_name: str
    text: str
    tool_calls: tuple[ToolCall, ...] = ()
    actions_taken: tuple[str, ...] = ()
    requires_human_approval: bool = False


class Worker(Protocol):
    domain: Domain
    name: str
    system_prompt: str

    def handle(self, request: WorkerRequest) -> WorkerReply: ...


def phrase(llm: SupportLlm, system: str, facts: str, fallback: str) -> str:
    """Let the model word the reply; keep the templated wording otherwise.

    The model never sees a decision to make - only the facts and how to say
    them - so `None` (offline, or a failed call) costs nothing but prose.
    """
    return llm.complete(system, facts) or fallback


# --------------------------------------------------------------------------
# Billing - refunds, payments, order disputes, returns
# --------------------------------------------------------------------------

BILLING_SYSTEM_PROMPT = """You are the Billing specialist for a consumer electronics company.
You handle refund requests, payment issues, order disputes and returns.
Work only from the order facts you are given: never invent an order, an amount or a policy,
and never promise a refund that the eligibility check did not grant.
Answer the customer in one or two sentences."""


def refund_wording(order: Order, eligibility: RefundEligibility) -> tuple[str, tuple[str, ...]]:
    """The customer-facing sentence and the audit trail for one eligibility
    result - the TypeScript worker's two final-message branches and its
    `actionsTaken` list, kept out of `handle()` so the pipeline stays legible."""
    if eligibility.eligible:
        return (
            f"Your refund of ${eligibility.refund_amount:.2f} for order #{order.id} "
            f"is pending manager approval.",
            (f"Identified order #{order.id}", "Eligibility: Yes", "Pending manager approval"),
        )
    return (
        f"Unfortunately, your order #{order.id} is not eligible for a refund: {eligibility.reason}",
        (f"Identified order #{order.id}", "Eligibility: No"),
    )


class BillingWorker:
    """Port of `billing.workflow.ts`: identify order -> check eligibility ->
    hold for a human. Refunds are money, so they always end at a person."""

    domain: Domain = "billing"
    name = "Billing Specialist"
    system_prompt = BILLING_SYSTEM_PROMPT

    def __init__(self, llm: SupportLlm, orders: dict[int, Order] = ORDERS) -> None:
        self._llm = llm
        self._orders = orders

    def handle(self, request: WorkerRequest) -> WorkerReply:
        found = lookup_orders(request.client_id, self._orders)
        calls = [
            ToolCall("lookup_orders", {"client_id": request.client_id}, f"{len(found)} order(s)")
        ]
        if not found:
            return WorkerReply(self.name, NO_ORDERS_TEXT, tuple(calls), ("No orders on file",))

        order = found[-1]  # "my last order" - the store already sorted by date
        eligibility = check_refund_eligibility(order.id, self._orders)
        calls.append(
            ToolCall("check_refund_eligibility", {"order_id": order.id}, eligibility.reason)
        )

        fallback, actions = refund_wording(order, eligibility)
        facts = (
            f'Customer message: "{request.message}"\n'
            f"Order #{order.id} ({order.product_name}), ${order.amount:.2f}, "
            f"status '{order.status}'.\n"
            f"Refund eligibility: {eligibility.reason}."
        )
        return WorkerReply(
            agent_name=self.name,
            text=phrase(self._llm, self.system_prompt, facts, fallback),
            tool_calls=tuple(calls),
            actions_taken=actions,
            # `requiresHumanApproval` in the TypeScript claim rules: a refund is
            # money leaving the company, so it never resolves inside the agent.
            requires_human_approval=eligibility.eligible,
        )


# --------------------------------------------------------------------------
# Technical - device faults, replacements, technician visits
# --------------------------------------------------------------------------

TECHNICAL_SYSTEM_PROMPT = """You are the Technical specialist for a consumer electronics company.
You handle device issues, broken screens, hardware failures, replacement requests,
and on-site technician visits.
Work only from the device and order facts you are given, and offer only the slot you are given.
Answer the customer in one or two sentences."""

NO_DEVICE_TEXT = (
    "I couldn't find a device on your account, so I can't open a repair. "
    "Please contact us with your purchase receipt for assistance."
)


def recommended_action(message: str) -> str:
    """`replace` when the message describes damage that cannot be repaired in
    place, `repair` otherwise - the TypeScript `recommendedAction`, as a rule."""
    text = message.lower()
    return "replace" if any(term in text for term in REPLACEMENT_TERMS) else "repair"


def identify_device(message: str, owned: list[Order]) -> Order:
    """Which of the customer's products is the message about?

    The TypeScript worker asks the model for a `deviceSku` and looks the
    warranty up with it. Offline that has to be a rule: score each owned product
    by how many of its name/SKU words the message mentions, and let the newest
    purchase win a tie - so "my laptop screen is cracked" finds the laptop, and
    a message that names nothing falls back to the most recent order.
    """

    def mentions(order: Order) -> int:
        text = message.lower()
        words = [*order.product_name.lower().split(), order.sku.lower()]
        return sum(1 for word in words if word in text)

    return max(reversed(owned), key=mentions)


class TechnicalWorker:
    """Port of `hardware.workflow.ts` with `scheduling.workflow.ts` folded in:
    diagnose the fault, then offer the first technician slot."""

    domain: Domain = "technical"
    name = "Technical Specialist"
    system_prompt = TECHNICAL_SYSTEM_PROMPT

    def __init__(self, llm: SupportLlm, orders: dict[int, Order] = ORDERS) -> None:
        self._llm = llm
        self._orders = orders

    def handle(self, request: WorkerRequest) -> WorkerReply:
        found = lookup_orders(request.client_id, self._orders)
        calls = [
            ToolCall("lookup_orders", {"client_id": request.client_id}, f"{len(found)} order(s)")
        ]
        if not found:
            return WorkerReply(self.name, NO_DEVICE_TEXT, tuple(calls), ("No device on file",))

        device = identify_device(request.message, found)
        action = recommended_action(request.message)
        slot = TECHNICIAN_SLOTS[0]
        fallback = (
            f"I've logged a {action} for your {device.product_name} (order #{device.id}). "
            f"Our earliest technician slot is {slot} — tell me a day and I'll book it."
        )
        facts = (
            f'Customer message: "{request.message}"\n'
            f"Device: {device.product_name} ({device.sku}), order #{device.id}.\n"
            f"Recommended action: {action}. Earliest technician slot: {slot}."
        )
        return WorkerReply(
            agent_name=self.name,
            text=phrase(self._llm, self.system_prompt, facts, fallback),
            tool_calls=tuple(calls),
            actions_taken=(
                f"Identified device: {device.sku}",
                f"Diagnosed: {action}",
                f"Offered slot {slot}",
            ),
        )


# --------------------------------------------------------------------------
# Triage - the generalist, and where anything unclassifiable lands
# --------------------------------------------------------------------------

TRIAGE_WORKER_SYSTEM_PROMPT = """\
You are the front-desk generalist for a consumer electronics company.
You answer warranty status inquiries, coverage questions and general product information,
and you hand anything else to the Billing or Technical specialist.
Work only from the coverage facts you are given.
Answer the customer in one or two sentences."""


class TriageWorker:
    """Port of `faq.workflow.ts`, minus its RAG lookup: the generalist answers
    from a fixed coverage table and owns the "no idea where this goes" case."""

    domain: Domain = "triage"
    name = "Triage Specialist"
    system_prompt = TRIAGE_WORKER_SYSTEM_PROMPT

    def __init__(self, llm: SupportLlm) -> None:
        self._llm = llm

    def handle(self, request: WorkerRequest) -> WorkerReply:
        tiers = "; ".join(f"{tier} — {cover}" for tier, cover in WARRANTY_COVERAGE.items())
        fallback = (
            f"Here's how our warranty tiers compare: {tiers}. "
            f"If this turns out to be a billing or a hardware matter, "
            f"say so and I'll hand you to that specialist."
        )
        facts = f'Customer message: "{request.message}"\nWarranty tiers: {tiers}.'
        return WorkerReply(
            agent_name=self.name,
            text=phrase(self._llm, self.system_prompt, facts, fallback),
            actions_taken=("Answered from the coverage table",),
        )
