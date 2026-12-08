"""Uji modul observabilitas tanpa FastAPI atau OpenTelemetry: middleware ASGI dipanggil langsung."""

import asyncio
import json
import logging
import sys
import uuid

from app.observability.context import correlation_headers, get_correlation_id, use_correlation_id
from app.observability.logging_setup import JsonFormatter
from app.observability.middleware import ObservabilityMiddleware


class JsonLineHandler(logging.Handler):
    """Menampung log sebagai dict. Diformat saat emit, selagi konteks request masih aktif."""

    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.setFormatter(JsonFormatter("uji-service"))
        self.entries: list[dict] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.entries.append(json.loads(self.format(record)))


class Result:
    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.entries: list[dict] = []
        self.error: Exception | None = None

    def response_header(self, name: bytes) -> bytes | None:
        return dict(self.sent[0]["headers"]).get(name)


async def empty_receive():
    return {"type": "http.request", "body": b"", "more_body": False}


async def discard_send(message):
    return None


def respond(status=200, seen=None):
    """Aplikasi ASGI palsu yang menjawab dengan status tertentu."""

    async def app(scope, receive, send):
        if seen is not None:
            seen["correlation_id"] = get_correlation_id()
        await send({"type": "http.response.start", "status": status, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    return app


async def explode(scope, receive, send):
    raise RuntimeError("meledak")


def run_request(app, path="/uji", method="GET", headers=None) -> Result:
    """Jalankan satu request lewat middleware, lalu kembalikan pesan ASGI dan log aksesnya."""
    result = Result()
    handler = JsonLineHandler()
    access_logger = logging.getLogger("app.access")
    previous_level = access_logger.level
    access_logger.addHandler(handler)
    access_logger.setLevel(logging.DEBUG)

    async def send(message):
        result.sent.append(message)

    scope = {"type": "http", "method": method, "path": path, "headers": headers or []}
    try:
        asyncio.run(ObservabilityMiddleware(app)(scope, empty_receive, send))
    except Exception as exc:  # dicatat supaya tes bisa memeriksa exception yang diteruskan
        result.error = exc
    finally:
        access_logger.removeHandler(handler)
        access_logger.setLevel(previous_level)
    result.entries = handler.entries
    return result


def test_json_formatter_writes_required_fields_on_one_line():
    record = logging.LogRecord("uji", logging.INFO, __file__, 1, "halo %s", ("dunia",), None)

    with use_correlation_id("cid-1"):
        line = JsonFormatter("demo-service").format(record)

    assert "\n" not in line
    entry = json.loads(line)
    assert entry["service"] == "demo-service"
    assert entry["level"] == "INFO"
    assert entry["message"] == "halo dunia"
    assert entry["correlation_id"] == "cid-1"
    assert entry["timestamp"].endswith("Z")
    assert "trace_id" in entry


def test_json_formatter_includes_extra_fields():
    logger = logging.getLogger("uji")
    record = logger.makeRecord(
        "uji", logging.INFO, __file__, 1, "x", (), None, extra={"http.status": 201, "duration_ms": 3.5}
    )

    entry = json.loads(JsonFormatter("demo-service").format(record))

    assert entry["http.status"] == 201
    assert entry["duration_ms"] == 3.5


def test_json_formatter_puts_traceback_in_exception_field():
    try:
        raise ValueError("meledak")
    except ValueError:
        record = logging.LogRecord("uji", logging.ERROR, __file__, 1, "gagal", (), sys.exc_info())

    line = JsonFormatter("demo-service").format(record)

    assert "\n" not in line
    assert "ValueError: meledak" in json.loads(line)["exception"]


def test_use_correlation_id_restores_previous_value():
    assert get_correlation_id() is None
    with use_correlation_id("abc"):
        assert get_correlation_id() == "abc"
        assert correlation_headers() == {"X-Correlation-ID": "abc"}
    assert get_correlation_id() is None
    assert correlation_headers() == {}


def test_middleware_reuses_valid_incoming_id_and_echoes_it():
    seen = {}

    result = run_request(respond(seen=seen), headers=[(b"x-correlation-id", b"abc-123")])

    assert seen["correlation_id"] == "abc-123"
    assert result.response_header(b"x-correlation-id") == b"abc-123"
    assert result.entries[0]["correlation_id"] == "abc-123"


def test_middleware_creates_uuid_when_header_is_missing():
    result = run_request(respond())

    value = result.response_header(b"x-correlation-id").decode()
    assert str(uuid.UUID(value)) == value


def test_middleware_replaces_unsafe_incoming_id():
    result = run_request(respond(), headers=[(b"x-correlation-id", b"jahat; DROP TABLE")])

    value = result.response_header(b"x-correlation-id").decode()
    assert value != "jahat; DROP TABLE"
    assert str(uuid.UUID(value)) == value


def test_middleware_writes_one_access_log_line_with_http_fields():
    result = run_request(respond(201), path="/v1/orders", method="POST")

    assert len(result.entries) == 1
    entry = result.entries[0]
    assert entry["level"] == "INFO"
    assert entry["http.method"] == "POST"
    assert entry["http.path"] == "/v1/orders"
    assert entry["http.status"] == 201
    assert entry["duration_ms"] >= 0
    assert entry["correlation_id"]


def test_health_check_is_logged_at_debug_level_only():
    assert run_request(respond(200), path="/health").entries[0]["level"] == "DEBUG"


def test_failed_requests_are_logged_at_warning_and_error_level():
    assert run_request(respond(404)).entries[0]["level"] == "WARNING"
    assert run_request(respond(503)).entries[0]["level"] == "ERROR"


def test_failing_health_check_is_not_hidden():
    assert run_request(respond(503), path="/health").entries[0]["level"] == "ERROR"


def test_middleware_logs_unhandled_exception_as_500_and_reraises():
    result = run_request(explode, path="/v1/orders", method="POST")

    assert isinstance(result.error, RuntimeError)
    entry = result.entries[0]
    assert entry["level"] == "ERROR"
    assert entry["http.status"] == 500
    assert "RuntimeError: meledak" in entry["exception"]


def test_correlation_id_stays_readable_for_outer_error_handler():
    """Handler 500 milik framework berjalan di luar middleware; ID korelasi harus masih terbaca."""
    seen = {}

    async def outer(scope, receive, send):
        try:
            await ObservabilityMiddleware(explode)(scope, receive, send)
        except RuntimeError:
            seen["correlation_id"] = get_correlation_id()

    scope = {"type": "http", "method": "GET", "path": "/uji", "headers": [(b"x-correlation-id", b"abc-123")]}
    asyncio.run(outer(scope, empty_receive, discard_send))

    assert seen["correlation_id"] == "abc-123"


def test_middleware_passes_through_non_http_scopes():
    called = {}

    async def app(scope, receive, send):
        called["type"] = scope["type"]

    asyncio.run(ObservabilityMiddleware(app)({"type": "lifespan"}, empty_receive, discard_send))

    assert called["type"] == "lifespan"
