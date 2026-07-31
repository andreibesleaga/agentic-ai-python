"""The audit agent: stage functions plus the pipeline that sequences them.

Port of the TypeScript `lib/agent/` directory - `nodes.py` mirrors `nodes.ts`
(one function per stage, each returning only its state delta) and `graph.py`
mirrors `graph.ts` (the stage order, the reducer, the halting approval gate and
the checkpoint/resume that keeps the earlier stages from re-running).
"""
