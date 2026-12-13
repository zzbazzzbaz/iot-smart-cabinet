import pytest
from httpx import ASGITransport, AsyncClient
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.core.config import Settings
from app.core.telemetry import configure_telemetry, parse_otlp_headers
from app.main import create_app


def test_parse_otlp_headers() -> None:
    assert parse_otlp_headers("none") == {}
    assert parse_otlp_headers("disabled") == {}
    assert parse_otlp_headers("k1=v1, k2 = v2=extra ") == {"k1": "v1", "k2": "v2=extra"}


def test_configure_telemetry_returns_none_when_disabled(test_settings: Settings) -> None:
    provider = configure_telemetry(test_settings)
    assert provider is None


@pytest.mark.asyncio
async def test_fastapi_instrumentation_records_http_span() -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))

    app = create_app(enable_telemetry=False)
    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider, exclude_spans=["receive", "send"])

    @app.get("/api/ping-trace")
    async def ping_trace() -> dict[str, str]:
        return {"ok": "true"}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/ping-trace")

    assert response.status_code == 200
    spans = exporter.get_finished_spans()
    assert any(span.name == "GET /api/ping-trace" for span in spans)
    provider.shutdown()
