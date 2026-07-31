"""Mock toolset for the demo. Each tool has a simple deterministic implementation
so the loop can show a complete execute -> reflect cycle without external services.
"""

from __future__ import annotations

from typing import Any

from loop import Step


async def dispatch(step: Step) -> Any:
    match step.tool:
        case "search":
            q = str(step.args.get("query", ""))
            return {"tool": "search", "query": q, "hits": ["doc-A", "doc-B"]}
        case "validate-evidence":
            return {"tool": "validate-evidence", "ok": True, "citations": step.evidence}
        case "draft":
            topic = str(step.args.get("topic", "untitled"))
            return {"tool": "draft", "topic": topic, "words": 120}
        case "execute":
            target = str(step.args.get("target", ""))
            return {"tool": "execute", "target": target, "status": "applied"}
        case "boom":
            # For testing the error-capture path.
            raise RuntimeError("intentional failure")
        case _:
            raise RuntimeError(f"unknown tool: {step.tool}")


REQUIRED_TOOLS = ("search", "validate-evidence")
