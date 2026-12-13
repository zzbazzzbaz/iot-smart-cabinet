from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings

DISABLED_VALUE = "disabled"


def parse_otlp_headers(raw_headers: str) -> dict[str, str]:
    cleaned = raw_headers.strip()
    if not cleaned or cleaned.lower() in {DISABLED_VALUE, "none"}:
        return {}

    headers: dict[str, str] = {}
    for pair in cleaned.split(","):
        item = pair.strip()
        if not item or "=" not in item:
            continue
        key, value = item.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key:
            headers[key] = value
    return headers


def configure_telemetry(settings: Settings) -> TracerProvider | None:
    endpoint = settings.otel_exporter_otlp_traces_endpoint.strip()
    if endpoint.lower() == DISABLED_VALUE:
        return None

    headers = parse_otlp_headers(settings.otel_exporter_otlp_headers)
    resource = Resource.create({"service.name": settings.otel_service_name})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=endpoint, headers=headers or None, timeout=5)
    provider.add_span_processor(BatchSpanProcessor(exporter, schedule_delay_millis=500))
    trace.set_tracer_provider(provider)

    httpx_instrumentor = HTTPXClientInstrumentor()
    if not httpx_instrumentor.is_instrumented_by_opentelemetry:
        httpx_instrumentor.instrument(tracer_provider=provider)

    return provider


def instrument_fastapi_app(app: FastAPI) -> None:
    FastAPIInstrumentor.instrument_app(app, exclude_spans=["receive", "send"])


def instrument_sqlalchemy_engine(engine: AsyncEngine) -> None:
    sync_engine = engine.sync_engine
    if getattr(sync_engine, "_is_instrumented_by_opentelemetry", False):
        return
    SQLAlchemyInstrumentor().instrument(engine=sync_engine)
