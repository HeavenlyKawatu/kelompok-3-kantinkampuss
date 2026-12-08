"""Log JSON satu baris ke stdout, lengkap dengan correlation_id dan trace_id."""

import json
import logging
import sys
from datetime import UTC, datetime

from app.observability.context import get_correlation_id

# Atribut bawaan LogRecord. Atribut lain (yang dikirim lewat extra=...) ikut ditulis ke JSON.
_STANDARD_ATTRS = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {"message", "asctime"}


def current_trace_id() -> str | None:
    """trace_id (32 karakter heks) dari span OpenTelemetry yang sedang aktif, atau None."""
    try:
        from opentelemetry import trace
    except ImportError:  # OpenTelemetry belum terpasang, mis. saat menjalankan uji tanpa dependensi penuh
        return None
    context = trace.get_current_span().get_span_context()
    return format(context.trace_id, "032x") if context.is_valid else None


class JsonFormatter(logging.Formatter):
    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        timestamp = datetime.fromtimestamp(record.created, tz=UTC).isoformat(timespec="milliseconds")
        entry = {
            "timestamp": timestamp.replace("+00:00", "Z"),
            "level": record.levelname,
            "service": self.service,
            "message": record.getMessage(),
            "correlation_id": get_correlation_id(),
            "trace_id": current_trace_id(),
        }
        for key, value in record.__dict__.items():
            if key not in _STANDARD_ATTRS and not key.startswith("_"):
                entry[key] = value
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False, default=str)


def configure_logging(service: str, level: str = "INFO") -> None:
    """Semua log, termasuk milik uvicorn, ditulis sebagai JSON satu baris ke stdout."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(service))

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())

    # uvicorn memasang handler teks sendiri; alihkan ke handler JSON di atas.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True
