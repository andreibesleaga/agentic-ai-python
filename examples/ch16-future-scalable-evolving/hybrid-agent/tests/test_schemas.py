"""Port of the TypeScript `tests/schemas.test.ts`, case for case."""

from __future__ import annotations

from schemas import Plan, Step, safe_parse_plan


def _parses(model: type[Plan] | type[Step], candidate: object) -> bool:
    """The Zod `safeParse(...).success` boolean, in pydantic terms."""
    try:
        model.model_validate(candidate)
    except Exception:
        return False
    return True


class TestStep:
    def test_accepts_a_typed_tool_step(self) -> None:
        assert _parses(Step, {"kind": "tool", "tool": "query_orders", "args": {"limit": 5}})

    def test_accepts_an_exec_step(self) -> None:
        assert _parses(Step, {"kind": "exec", "command": "echo hi"})

    def test_rejects_unknown_kind(self) -> None:
        assert not _parses(Step, {"kind": "magic"})


class TestPlan:
    def test_requires_at_least_one_step(self) -> None:
        assert not _parses(Plan, {"steps": []})

    def test_accepts_a_mixed_plan(self) -> None:
        plan = safe_parse_plan(
            {
                "steps": [
                    {"kind": "tool", "tool": "query_orders", "args": {"limit": 1}},
                    {"kind": "exec", "command": "ls"},
                ]
            }
        )
        assert plan is not None
        assert len(plan.steps) == 2

    def test_rejects_non_list_steps(self) -> None:
        assert safe_parse_plan({"steps": "not-a-list"}) is None

    def test_rejects_entirely_malformed_input(self) -> None:
        assert safe_parse_plan({"_parseError": "garbage"}) is None
