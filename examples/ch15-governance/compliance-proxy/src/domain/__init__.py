"""Domain layer — the innermost ring of the hexagon.

Pure vocabulary only: data contracts (`types.py`) and the four ports the outer
rings implement (`policy_engine`, `circuit_breaker`, `audit_logger`,
`semantic_firewall`). Nothing in here imports `application`, `infrastructure`
or `adapters`; nothing in here touches the filesystem, the network, the clock
or the environment. That one-way dependency rule is the teaching point of
Chapter 15's example — it is what lets the policy engine, firewall, breaker and
audit logger be swapped independently.
"""
