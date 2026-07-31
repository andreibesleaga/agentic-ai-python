"""Adapter layer — the only layer that changed shape in the Python port.

TypeScript drives the same domain/application/infrastructure code with Fastify
and its plugin set; here it is FastAPI + uvicorn, `httpx.AsyncClient` for the
upstream hop, `pyjwt` for bearer tokens, and a small in-process rate limiter
standing in for `@fastify/rate-limit`. Everything inside those adapters is
plumbing: no policy decision is made here.
"""
