"""Application layer — one use case, the guard chain.

`RequestPipeline` orchestrates the domain ports in a fixed order and writes an
audit record for every outcome. It imports `domain` and nothing else: it has no
idea whether it is being driven by FastAPI, a CLI, or a test.
"""
