"""Observabilitas: log JSON, ID korelasi, dan trace OpenTelemetry.

Paket ini disalin identik ke ketiga service (tanpa paket bersama). Cara pakai di app/main.py:

    app = FastAPI(...)
    setup_observability(app)
"""

import os

from app.observability.context import (
    CORRELATION_HEADER,
    correlation_headers,
    get_correlation_id,
    set_correlation_id,
    use_correlation_id,
)
from app.observability.logging_setup import configure_logging
from app.observability.middleware import ObservabilityMiddleware
from app.observability.tracing import consumer_span, inject_trace_headers, setup_tracing

__all__ = [
    "CORRELATION_HEADER",
    "consumer_span",
    "correlation_headers",
    "get_correlation_id",
    "inject_trace_headers",
    "set_correlation_id",
    "setup_observability",
    "use_correlation_id",
]


def setup_observability(app, service_name: str = "unknown-service") -> None:
    """Pasang log JSON, middleware ID korelasi, dan tracing pada aplikasi FastAPI."""
    service = os.getenv("SERVICE_NAME", service_name)
    configure_logging(service, os.getenv("LOG_LEVEL", "INFO"))
    app.add_middleware(ObservabilityMiddleware)
    # Harus terakhir: span OpenTelemetry harus membungkus middleware kita supaya
    # trace_id sudah ada saat log akses ditulis.
    setup_tracing(app, service_name=service)
