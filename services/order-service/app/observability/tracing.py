"""Setup OpenTelemetry: trace dikirim ke Jaeger lewat OTLP HTTP.

Import OpenTelemetry dilakukan di dalam fungsi, jadi mengimpor modul ini tidak menjalankan apa pun.
"""

import os
from collections.abc import Iterator, Mapping
from contextlib import contextmanager


def setup_tracing(app, service_name: str) -> None:
    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    # Tanpa endpoint (mis. saat uji unit), span tetap dibuat sehingga trace_id ada di log,
    # tetapi tidak dikirim ke mana pun.
    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        # Kirim tiap 1 detik (bawaan 5 detik) supaya trace cepat muncul di Jaeger saat demo.
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(), schedule_delay_millis=1000))
    trace.set_tracer_provider(provider)

    # /health dipanggil healthcheck tiap 10 detik; tanpa pengecualian ini Jaeger penuh trace sampah.
    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider, excluded_urls="/health")

    try:
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    except ImportError:  # service ini tidak memakai httpx
        return
    # Menambahkan header traceparent pada panggilan keluar (order-service -> menu-service).
    instrumentor = HTTPXClientInstrumentor()
    if not getattr(instrumentor, "is_instrumented_by_opentelemetry", False):
        instrumentor.instrument(tracer_provider=provider)


def inject_trace_headers(headers: dict) -> dict:
    """Isi header pesan (mis. RabbitMQ) dengan traceparent dari span aktif. Dipakai publisher."""
    from opentelemetry.propagate import inject

    inject(headers)
    return headers


@contextmanager
def consumer_span(name: str, headers: Mapping | None = None) -> Iterator:
    """Mulai span consumer sebagai anak dari trace pengirim, lewat header traceparent pada pesan."""
    from opentelemetry import trace
    from opentelemetry.propagate import extract

    carrier = {}
    for key, value in (headers or {}).items():
        if isinstance(value, bytes):
            value = value.decode()
        if isinstance(value, str):
            carrier[str(key)] = value
    tracer = trace.get_tracer("app.consumer")
    with tracer.start_as_current_span(name, context=extract(carrier), kind=trace.SpanKind.CONSUMER) as span:
        yield span
