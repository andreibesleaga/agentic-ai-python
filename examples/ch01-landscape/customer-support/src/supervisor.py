"""The supervisor: one classifier, one dispatch table, one transcript.

The TypeScript original builds this out of a LangGraph `StateGraph` - a triage
node, four worker nodes, conditional edges, a `MemorySaver` checkpointer. This
port is deliberately a plain class, because at Chapter 1 the graph library is
scenery: what a reader needs to see is that a supervisor *classifies* and
*delegates*, and that both halves are ordinary code they could have written.
Chapter 17 is where LangGraph earns its keep (interrupts, checkpoints, resume).

Routing order of preference:

  1. ask the model (`TRIAGE_SYSTEM_PROMPT`) and accept the answer only if it
     names a domain this supervisor actually has a worker for - the port's
     stand-in for the TypeScript zod enum validating the model's output;
  2. otherwise fall back to :func:`route_by_keywords`.

Step 2 covers three cases with one line: no key, a failed call, and a model that
answered something unusable.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from llm import SupportLlm
from routing import TRIAGE_SYSTEM_PROMPT, Domain, RouteDecision, route_by_keywords
from workers import Worker, WorkerReply, WorkerRequest

# The model reports no confidence of its own (it answers with one word), so the
# LLM route carries a fixed, honest number rather than a fabricated one.
LLM_ROUTE_CONFIDENCE = 0.9

# The supervisor's acknowledgement, verbatim from the TypeScript triage node.
HANDOFF_TEMPLATE = "I'll connect you to our {domain} specialist..."


@dataclass(frozen=True)
class Transcript:
    """One customer turn, end to end - the CLI's answer to the TypeScript
    version's stream of AG-UI events."""

    client_id: str
    message: str
    decision: RouteDecision
    handoff: str
    reply: WorkerReply

    def lines(self) -> list[str]:
        """The printable transcript - and the assertion surface of the
        end-to-end test, which is why it is data rather than `print()` calls."""
        agent = self.reply.agent_name
        resolution = "resolved"
        if self.reply.requires_human_approval:
            resolution = "pending manager approval"
        return [
            f"Customer ({self.client_id}): {self.message}",
            "",
            f"[Supervisor] route: {self.decision.domain} "
            f"(confidence {self.decision.confidence:.2f}, "
            f"via {self.decision.source} - {self.decision.summary})",
            f"[Supervisor] {self.handoff}",
            *[
                f"[{agent}] tool {call.signature()} -> {call.result}"
                for call in self.reply.tool_calls
            ],
            f"[{agent}] {self.reply.text}",
            *[f"[{agent}] action: {action}" for action in self.reply.actions_taken],
            f"[Supervisor] resolution: {resolution}",
        ]


class Supervisor:
    """Routes a customer message to exactly one worker and records the handoff."""

    def __init__(self, workers: Mapping[Domain, Worker], llm: SupportLlm) -> None:
        self._workers = dict(workers)
        self._llm = llm

    def route(self, message: str) -> RouteDecision:
        answer = self._llm.complete(TRIAGE_SYSTEM_PROMPT, f'Customer message: "{message}"')
        domain = (answer or "").strip().strip('".').lower()
        if domain in self._workers:
            return RouteDecision(
                domain=domain,  # type: ignore[arg-type]  # checked against the worker table above
                confidence=LLM_ROUTE_CONFIDENCE,
                summary="classified by the routing model",
                source="llm",
            )
        return route_by_keywords(message)

    def handle(self, client_id: str, message: str) -> Transcript:
        decision = self.route(message)
        worker = self._workers[decision.domain]
        reply = worker.handle(WorkerRequest(client_id=client_id, message=message))
        return Transcript(
            client_id=client_id,
            message=message,
            decision=decision,
            handoff=HANDOFF_TEMPLATE.format(domain=decision.domain.capitalize()),
            reply=reply,
        )
