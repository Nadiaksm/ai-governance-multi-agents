"""Initialisation OpenTelemetry : export des spans en JSONL (auditable, sans backend externe)."""
import json
import os
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult


class JsonlSpanExporter(SpanExporter):
    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        open(path, "w").close()

    def export(self, spans):
        with open(self.path, "a", encoding="utf-8") as f:
            for s in spans:
                f.write(json.dumps({
                    "name": s.name,
                    "trace_id": format(s.context.trace_id, "032x"),
                    "span_id": format(s.context.span_id, "016x"),
                    "parent_id": format(s.parent.span_id, "016x") if s.parent else None,
                    "start_ns": s.start_time,
                    "end_ns": s.end_time,
                    "attributes": dict(s.attributes or {}),
                    "status": s.status.status_code.name,
                    "events": [{"name": e.name, "attributes": dict(e.attributes or {})} for e in s.events],
                }, ensure_ascii=False, default=str) + "\n")
        return SpanExportResult.SUCCESS

    def shutdown(self):
        pass


def init_tracing(out_dir: str = "out") -> TracerProvider:
    provider = TracerProvider(resource=Resource.create({"service.name": "gouvernance-agentique"}))
    provider.add_span_processor(SimpleSpanProcessor(JsonlSpanExporter(os.path.join(out_dir, "traces.jsonl"))))
    return provider
