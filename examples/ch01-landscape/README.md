# Chapter 1 — The TypeScript Agentic Landscape

Notes for Chapter 1 of *Agentic AI Architectures: Multi-Agent System Patterns with TypeScript*
(Python replica). Three contrasting reference implementations, one per architectural shape the
chapter compares. Each has its own README with the deep docs — this page is a pointer.

## Examples

| # | Project | Stack | What it shows |
| - | ------- | ----- | -------------- |
| 1 | [`eco-pharma-redesigner/`](eco-pharma-redesigner/) | `google-genai` | Tightly-coupled **sequential pipeline** — illustrates the "PoC Trap" the chapter warns against |
| 2 | [`enterprise-risk-auditor/`](enterprise-risk-auditor/) | `openai` + `httpx` | Full **agentic pipeline** as a CLI (no HITL frontend) |
| 3 | [`customer-support/`](customer-support/) | `openai` via OpenRouter | Simplified **supervisor-pattern CLI** — no LangGraph, no monorepo |

All three are implemented and tested (see each project's own README for how to run it and for its
"Simplifications vs the TypeScript version" section). The TypeScript original lives at
[`agentic-ai-architectures/examples/ch01-landscape`](https://github.com/andreibesleaga/agentic-ai-architectures/tree/main/examples/ch01-landscape).
