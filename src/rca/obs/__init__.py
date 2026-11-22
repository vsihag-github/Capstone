"""Tracing and its safety rules (T16). Import from here: `from rca.obs import get_tracer`."""

from rca.obs.tracing import NoopTracer, Tracer, build, configured, get_tracer, set_tracer, tool_span, trace_event

__all__ = ["NoopTracer", "Tracer", "build", "configured", "get_tracer", "set_tracer", "tool_span", "trace_event"]
