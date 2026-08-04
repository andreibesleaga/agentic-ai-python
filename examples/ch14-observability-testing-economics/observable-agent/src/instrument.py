"""Ch14 §14.9 — OpenTelemetry init, with a no-op fallback.

Port of the TypeScript `src/instrument.ts`, with one substitution the port plan
sanctions: **Traceloop is dropped**. The TypeScript version relies on
`@traceloop/node-server-sdk` to auto-instrument the OpenAI / Anthropic SDKs on
construction; the Python port hand-writes the same three spans
(`agent.execute`, `agent.plan`, `verifier.check`) with the same GenAI
semantic-convention attributes, so there is nothing left for an auto-
instrumentor to add and one fewer cloud-flavoured dependency to explain.

Default exporter: `ConsoleSpanExporter` — zero-setup demo on stdout.
Override: set `OTEL_EXPORTER_OTLP_ENDPOINT` to any OTLP/HTTP receiver
(Langfuse, Phoenix, Jaeger, Datadog, ...) per §14.3.

Privacy default per §14.2.3: prompt / response bodies are NOT captured. The
agent only ever sets metadata attributes (model id, token counts, goal length)
— never message content.

**Why the import is guarded.** `opentelemetry-sdk` *is* a declared dependency of
this repo (see `pyproject.toml`), so in a normal install the real SDK is what
runs — `OTEL_AVAILABLE` is `True` and these are genuine OTel spans. The guard
exists for the case where someone vendors this single example out of the repo
without its dependency set: the import sits behind a `try/except ImportError`
and degrades to a tiny no-op tracer implementing the same four-method span
surface, so the example still runs rather than failing at import. The OTLP path
needs one more package (`opentelemetry-exporter-otlp-proto-http`, the `otlp`
extra); the console path needs nothing beyond the base dependency.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Protocol

try:  # pragma: no cover - exercised by whichever branch the environment has
    from opentelemetry import trace as _otel_trace
    from opentelemetry.sdk.resources import Resource as _Resource
    from opentelemetry.sdk.trace import TracerProvider as _TracerProvider
    from opentelemetry.sdk.trace.export import (
        ConsoleSpanExporter as _ConsoleSpanExporter,
    )
    from opentelemetry.sdk.trace.export import (
        SimpleSpanProcessor as _SimpleSpanProcessor,
    )
    from opentelemetry.trace import Status as _Status
    from opentelemetry.trace import StatusCode as _StatusCode

    OTEL_AVAILABLE = True
except ImportError:  # pragma: no cover - see above
    OTEL_AVAILABLE = False

SERVICE_NAME = "ch14-observable-agent"


class Span(Protocol):
    """The slice of the OTel span API this example uses.

    Both the real SDK span and :class:`NoopSpan` satisfy it, so `agent.py` and
    `verifier.py` are written once and run either way.
    """

    def set_attribute(self, key: str, value: Any) -> None: ...

    def add_event(self, name: str, attributes: dict[str, Any] | None = None) -> None: ...


class NoopSpan:
    """Records nothing. Used when `opentelemetry-sdk` is not installed."""

    def set_attribute(self, key: str, value: Any) -> None:
        return None

    def add_event(self, name: str, attributes: dict[str, Any] | None = None) -> None:
        return None


class Tracer(Protocol):
    """`with tracer.start_as_current_span(name) as span:` — the only call shape used."""

    def start_as_current_span(self, name: str) -> Any: ...


class NoopTracer:
    @contextmanager
    def start_as_current_span(self, name: str) -> Iterator[NoopSpan]:
        yield NoopSpan()


_initialised = False


def init_tracing() -> bool:
    """Install the tracer provider. Returns True when real OTel is wired up.

    Idempotent: `main.py` calls it once at startup, tests never call it (the
    no-op path needs no setup, and the real path would print spans into the
    test output).
    """
    global _initialised

    # §14.2.3 privacy default — opt in explicitly, never by accident.
    os.environ.setdefault("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "false")

    if not OTEL_AVAILABLE:
        return False
    if _initialised:
        return True

    resource = _Resource.create({"service.name": SERVICE_NAME})
    provider = _TracerProvider(resource=resource)

    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")
    exporter: Any
    if endpoint:
        # Separate package from the SDK — guarded on its own so a missing OTLP
        # exporter degrades to the console rather than crashing the run.
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                OTLPSpanExporter,
            )

            exporter = OTLPSpanExporter(endpoint=endpoint)
        except ImportError:
            exporter = _ConsoleSpanExporter()
    else:
        exporter = _ConsoleSpanExporter()

    # SimpleSpanProcessor, not Batch: the TypeScript original passes
    # `disableBatch: true` for the same reason — a teaching demo should flush
    # its spans while you are still looking at the terminal.
    provider.add_span_processor(_SimpleSpanProcessor(exporter))
    _otel_trace.set_tracer_provider(provider)
    _initialised = True
    return True


def get_tracer(name: str) -> Tracer:
    """Real OTel tracer when the SDK is installed, else the no-op one."""
    if not OTEL_AVAILABLE:
        return NoopTracer()
    return _otel_trace.get_tracer(name)


def set_ok(span: Span) -> None:
    """`span.setStatus({code: SpanStatusCode.OK})` in the TypeScript original."""
    if OTEL_AVAILABLE and not isinstance(span, NoopSpan):
        span.set_status(_Status(_StatusCode.OK))  # type: ignore[attr-defined]


def set_error(span: Span, message: str) -> None:
    """`span.setStatus({code: SpanStatusCode.ERROR, message})`."""
    if OTEL_AVAILABLE and not isinstance(span, NoopSpan):
        span.set_status(_Status(_StatusCode.ERROR, message))  # type: ignore[attr-defined]
