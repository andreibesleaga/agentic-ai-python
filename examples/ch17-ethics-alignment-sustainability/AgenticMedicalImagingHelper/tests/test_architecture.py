"""The clean-architecture rule, as a test.

Chapter 17's teaching point is that this system's structure is inspectable, so
the structure gets asserted rather than described. Two properties:

1. **Dependencies point inward only.** `domain` imports nothing but `domain`;
   `application` imports nothing but `domain` — no LangGraph, no Pillow, no
   `google-genai`, no filesystem adapters; `adapters` is the only package that
   imports LangGraph.
2. **Both `GeminiClient` implementations really match the port**, so the fake
   the end-to-end tests inject cannot silently drift from the real client.

These tests read the source with `ast` rather than importing it, so an
accidental outward import is caught even if it would have worked at runtime.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest
from domain.ports import GeminiClient
from fakes import FakeGeminiClient
from infrastructure.gemini_client import GeminiAnalysisClient, OfflineVisionModel

SRC = Path(__file__).resolve().parent.parent / "src"

INNER_TO_OUTER = {
    "domain": {"application", "infrastructure", "adapters", "langgraph", "PIL", "google"},
    "application": {"infrastructure", "adapters", "langgraph", "PIL", "google"},
    "infrastructure": {"application", "adapters", "langgraph"},
}

PORT_METHODS = ("analyze_image", "synthesize_series", "analyze_evolution")


def imported_roots(module_path: Path) -> set[str]:
    """Every top-level package name this module imports, including imports
    nested inside functions."""
    tree = ast.parse(module_path.read_text(encoding="utf-8"))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


@pytest.mark.parametrize("layer", sorted(INNER_TO_OUTER))
def test_a_layer_never_imports_an_outer_one(layer: str) -> None:
    forbidden = INNER_TO_OUTER[layer]
    modules = sorted((SRC / layer).glob("*.py"))
    assert modules, f"no modules found in {layer}/"

    for module in modules:
        offenders = imported_roots(module) & forbidden
        assert not offenders, f"{layer}/{module.name} imports outward: {sorted(offenders)}"


def test_only_the_adapter_layer_knows_langgraph() -> None:
    importers = {
        path.relative_to(SRC).as_posix()
        for path in SRC.rglob("*.py")
        if "langgraph" in imported_roots(path)
    }
    assert importers == {"adapters/langgraph_agent.py"}


def test_the_domain_layer_performs_no_io() -> None:
    io_packages = {"pathlib", "os", "io", "json", "shutil", "socket", "subprocess", "tempfile"}
    for module in sorted((SRC / "domain").glob("*.py")):
        assert not imported_roots(module) & io_packages, f"domain/{module.name} does I/O"


def test_the_domain_layer_reads_no_clock() -> None:
    for module in sorted((SRC / "domain").glob("*.py")):
        assert not imported_roots(module) & {"time", "datetime", "random"}


@pytest.mark.parametrize("implementation", [GeminiAnalysisClient, FakeGeminiClient])
def test_both_client_implementations_match_the_port(implementation: type) -> None:
    for name in PORT_METHODS:
        expected = inspect.signature(getattr(GeminiClient, name))
        actual = inspect.signature(getattr(implementation, name))
        assert list(actual.parameters) == list(expected.parameters), name


def test_the_real_client_is_usable_as_the_port() -> None:
    client: GeminiClient = GeminiAnalysisClient(OfflineVisionModel())
    assert all(callable(getattr(client, name)) for name in PORT_METHODS)
