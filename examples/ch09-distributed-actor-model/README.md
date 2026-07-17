# Chapter 9 — The Distributed Actor Model (excluded from this replica)

Notes for Chapter 9 of *Agentic AI Architectures: Multi-Agent System Patterns with TypeScript*.

## What the TypeScript original demonstrates

`kaiban-distributed` — the Global Research Swarm: an orchestrator fans work out across N
competing searcher actors (BullMQ competing consumers on Redis), a writer node fans results back
in, then a reviewer, an editor, and a Human-in-the-Loop publish/revise/reject gate. Every hop goes
through a message broker (Redis / Kafka) rather than a direct call, demonstrating location
transparency and fault tolerance (chaos-mode node crashes, automatic re-queue) at the scale a
single-process agent cannot reach. Deployable via Docker Compose or Kubernetes (HPA on queue
depth).

## Why it is not ported

Per the replication plan (`PYTHON-PHP-REPLICATION-PLAN.md`, §6): `kaiban-distributed` is
**~299 files / ~28,800 LOC** — a full distributed actor *platform* (Redis, BullMQ, Kafka,
socket.io, Express, OpenTelemetry, a React Kanban board, Docker Compose, and Kubernetes manifests),
not a single teachable example. Porting it would mean re-implementing a production-grade
distributed-systems platform in Python, which is out of scope for a book-companion code replica.
It is excluded from both the Python and PHP replicas.

## Where to look instead

- TypeScript original: [`agentic-ai-architectures/examples/ch09-distributed-actor-model`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch09-distributed-actor-model)
- For a single-process stepping stone toward the same Fan-Out/Fan-In topology, see
  [`ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper`](../ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/)
  once implemented — it expresses fan-out/fan-in inside one process with `langgraph`, without a
  broker or competing-consumer queues.

**Note**: `kaiban-distributed` is licensed GPL-3.0 in the TypeScript repo; review its LICENSE file
before any proprietary integration.
