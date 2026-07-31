"""Application layer: the three use cases.

Each one orchestrates a single step of the pipeline over an injected
:class:`GeminiClient` port. No LangGraph import lives in here — swapping the
graph adapter for a plain loop would not touch a line of this package.
"""
