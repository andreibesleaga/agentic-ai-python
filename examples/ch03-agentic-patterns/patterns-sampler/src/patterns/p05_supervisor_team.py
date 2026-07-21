"""05 - Multi-Agent Collaboration, vertical (supervisor team)

Scenario: "produce a 3-bullet explainer on MCP." A supervisor decomposes the
job and delegates down a chain of role-specialised agents - researcher ->
writer -> editor (each a role system-prompt over the SAME Llm) - then stitches
their reports back into the final answer. The trace shows delegation going
down and reports coming up: the debuggability argument for going vertical
first.
"""

from __future__ import annotations

from llm import Llm, LlmRequest, parse_json
from pydantic import BaseModel

from patterns.common import PatternResult, RunOpts, runtime


class FactsModel(BaseModel):
    facts: list[str]


class BulletsModel(BaseModel):
    bullets: list[str]


ROLES = {
    "researcher": (
        "You are a researcher. Gather key facts about the topic. Reply ONLY JSON "
        '{"facts":string[]} with 3 facts.'
    ),
    "writer": (
        "You are a writer. Turn the given facts into exactly 3 crisp bullets. "
        'Reply ONLY JSON {"bullets":string[]}.'
    ),
    "editor": (
        "You are an editor. Tighten each bullet to one sentence, keep exactly 3. "
        'Reply ONLY JSON {"bullets":string[]}.'
    ),
}

SCRIPT: list[str] = [
    # researcher
    '{"facts":["MCP is an open protocol connecting LLM apps to tools and data",'
    '"It uses a client-server model that standardises the tool/resource boundary",'
    '"Introduced by Anthropic in 2024, it saw broad multi-vendor adoption"]}',
    # writer
    '{"bullets":["MCP is an open standard that lets LLM apps reach tools and data '
    'through one protocol.","Its client-server model means any compliant server '
    'plugs into any compliant client.","Introduced by Anthropic in 2024, MCP now '
    'has wide multi-vendor support."]}',
    # editor
    '{"bullets":["MCP is an open standard connecting LLM apps to tools and data via '
    'one protocol.","Its client-server design lets any compliant server plug into any '
    'compliant client.","Introduced by Anthropic in 2024, MCP now enjoys broad '
    'multi-vendor support."]}',
]


def validate_bullets(bullets: list[str]) -> bool:
    """Enforce the supervisor's contract: exactly 3 non-empty bullets. Pure."""
    return len(bullets) == 3 and all(b.strip() for b in bullets)


def run(llm: Llm, opts: RunOpts | None = None) -> PatternResult:
    tracer, _clock = runtime(opts)
    topic = "the Model Context Protocol (MCP)"
    roles_called: list[str] = []

    tracer.trace("supervisor", f'decompose: research -> write -> edit "{topic}"')

    # 1. delegate down to the researcher
    tracer.trace("delegate ->", "researcher")
    r_res = llm.complete(
        LlmRequest(system=ROLES["researcher"], user=f"Topic: {topic}", json_mode=True)
    )
    roles_called.append("researcher")
    facts = parse_json(FactsModel, r_res.text)
    if not facts.ok:
        raise RuntimeError(f"researcher: {facts.error}")
    tracer.trace("report <-", {"from": "researcher", "facts": len(facts.value.facts)})

    # 2. delegate down to the writer
    tracer.trace("delegate ->", "writer")
    w_res = llm.complete(
        LlmRequest(
            system=ROLES["writer"],
            user="Facts:\n- " + "\n- ".join(facts.value.facts),
            json_mode=True,
        )
    )
    roles_called.append("writer")
    draft = parse_json(BulletsModel, w_res.text)
    if not draft.ok:
        raise RuntimeError(f"writer: {draft.error}")
    tracer.trace("report <-", {"from": "writer", "bullets": len(draft.value.bullets)})

    # 3. delegate down to the editor
    tracer.trace("delegate ->", "editor")
    e_res = llm.complete(
        LlmRequest(
            system=ROLES["editor"],
            user="Bullets:\n- " + "\n- ".join(draft.value.bullets),
            json_mode=True,
        )
    )
    roles_called.append("editor")
    edited = parse_json(BulletsModel, e_res.text)
    if not edited.ok:
        raise RuntimeError(f"editor: {edited.error}")
    tracer.trace("report <-", {"from": "editor", "bullets": len(edited.value.bullets)})

    # supervisor stitches and QA-checks the contract
    bullets = edited.value.bullets
    tracer.trace(
        "supervisor", "assembled 3 bullets OK" if validate_bullets(bullets) else "contract failed"
    )
    for bullet in bullets:
        tracer.trace("bullet", bullet)

    return PatternResult(
        title="05 - Supervisor team",
        summary=f"assembled {len(bullets)}-bullet explainer via {' -> '.join(roles_called)}",
        lines=tracer.lines,
        calls=len(roles_called),
        data={"bullets": bullets, "rolesCalled": roles_called},
    )
