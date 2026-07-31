"""The audit pipeline and its approval gate (port of `lib/agent/graph.ts`).

The TypeScript original builds a LangGraph.js `StateGraph` with declared
channels, `interruptAfter: ['approval_gate']`, and a `MemorySaver` checkpointer.
This port keeps every observable property of that graph and drops the framework:

  - **Channels -> one reducer.** `messages` concatenates; every other field is
    last-write-wins (`n ?? p`). :func:`apply_delta` is the single place state is
    merged, so nodes stay pure delta producers.
  - **Interrupt -> return + checkpoint.** `invoke()` runs research -> compliance
    -> analyze -> approval_gate and then *stops*, saving the state under a
    thread id. Nothing is finalized without a human.
  - **Resume -> `update_state()` + `invoke(None)`.** Writing the CISO's decision
    and re-invoking continues from the saved checkpoint: `finalize` or `reject`
    runs, and research/compliance/analysis are **not** re-executed - no
    re-scrape, no second LLM bill.

That last property is the entire pedagogical point of the halting gate, so it is
implemented literally and tested directly.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from state import VendorRiskState

from agent.nodes import (
    Services,
    analysis_node,
    approval_gate_node,
    compliance_node,
    finalize_node,
    reject_node,
    research_node,
)

END = "__end__"

Node = Callable[[VendorRiskState, Services], dict[str, Any]]

# Process-wide checkpoint store. The TypeScript version keeps a module-level
# `MemorySaver` so both API routes see the same threads; a CLI has the same need
# across two `invoke` calls, so the same trick applies.
CHECKPOINTS: dict[str, VendorRiskState] = {}


def apply_delta(state: VendorRiskState, delta: dict[str, Any]) -> VendorRiskState:
    """The channel reducers, in one function. Returns a NEW state - callers
    never observe a half-applied update."""
    messages = [*state.messages, *delta.get("messages", [])]
    fields = {key: value for key, value in delta.items() if key != "messages"}
    return replace(state, messages=messages, **fields)


def route_approval(state: VendorRiskState) -> str:
    """Routes after the approval gate based on the CISO's decision. No decision
    recorded -> nothing to route to (the real halt is the interrupt in
    :meth:`RiskGraph.invoke`, which stops the run before we reach here)."""
    if state.approved is True:
        return "finalize"
    if state.approved is False:
        return "reject"
    return END


class RiskGraph:
    """The compiled pipeline: four stages, an interrupt, and two terminals."""

    STAGES: tuple[tuple[str, Node], ...] = (
        ("research", research_node),
        ("compliance", compliance_node),
        ("analyze", analysis_node),
        ("approval_gate", approval_gate_node),
    )
    INTERRUPT_AFTER = ("approval_gate",)
    TERMINALS: dict[str, Node] = {"finalize": finalize_node, "reject": reject_node}

    def __init__(
        self,
        services: Services | None = None,
        checkpoints: dict[str, VendorRiskState] | None = None,
    ) -> None:
        self.services = services or Services()
        self._checkpoints = CHECKPOINTS if checkpoints is None else checkpoints

    def invoke(self, state: VendorRiskState | None, thread_id: str) -> VendorRiskState:
        """`state` given -> a fresh run that halts at the gate.
        `state=None` -> resume the checkpoint saved under `thread_id`."""
        if state is None:
            if thread_id not in self._checkpoints:
                raise KeyError(f"no checkpoint saved for thread {thread_id!r}")
            return self._resume(self._checkpoints[thread_id], thread_id)

        current = copy.deepcopy(state)
        for name, node in self.STAGES:
            current = apply_delta(current, node(current, self.services))
            if name in self.INTERRUPT_AFTER:
                self._checkpoints[thread_id] = current
                return current
        return current  # pragma: no cover - the gate always interrupts

    def _resume(self, state: VendorRiskState, thread_id: str) -> VendorRiskState:
        target = route_approval(state)
        if target == END:
            return state
        current = apply_delta(state, self.TERMINALS[target](state, self.services))
        self._checkpoints[thread_id] = current
        return current

    def update_state(self, thread_id: str, **delta: Any) -> VendorRiskState:
        """Writes the CISO's decision into the checkpointed state, exactly like
        LangGraph's `graph.updateState(config, {approved})`."""
        if thread_id not in self._checkpoints:
            raise KeyError(f"no checkpoint saved for thread {thread_id!r}")
        current = apply_delta(self._checkpoints[thread_id], delta)
        self._checkpoints[thread_id] = current
        return current


def create_risk_graph(
    services: Services | None = None,
    checkpoints: dict[str, VendorRiskState] | None = None,
) -> RiskGraph:
    """Mirrors the TypeScript `createRiskGraph()` factory."""
    return RiskGraph(services=services, checkpoints=checkpoints)
