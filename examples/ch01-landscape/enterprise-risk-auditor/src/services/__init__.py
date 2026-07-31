"""Everything the agent reaches outside itself.

Port of the TypeScript `lib/services/` directory - `auditor.py` mirrors
`auditor.ts` (Firecrawl scrape + Tavily search, here over plain `httpx`, each
with a fixture twin for keyless runs) and `compliance.py` mirrors
`compliance.ts` (the internal policy baseline and the gap check).
"""
