"""The eight ch03 pattern demos. Each module exports:

  - `run(llm, opts=None)` - executes one fixed scenario, prints a trace, and
    returns a :class:`~patterns.common.PatternResult` whose `data` carries the
    pattern-specific, test-checkable outcome. `p04_planning_dag.run` is `async`
    (it uses `asyncio.gather` for the ready-set); every other `run` is sync.
  - `SCRIPT` - the ordered MockLlm reply queue that reproduces the scenario.
  - pure helper(s) - the load-bearing logic, exported for unit tests.
"""
