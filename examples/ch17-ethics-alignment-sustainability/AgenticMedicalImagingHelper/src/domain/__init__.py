"""Domain layer: entities, errors and the fairness probe.

The innermost ring of the clean architecture. Nothing in here imports from
`application`, `infrastructure` or `adapters`, and nothing in here performs
I/O, reads the environment or looks at a clock.
"""
