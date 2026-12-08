"""Middleware ASGI murni: ID korelasi dan log akses (satu baris JSON per request).

Sengaja ASGI murni, bukan BaseHTTPMiddleware: contextvar tetap terbaca di handler dan
respons tidak dibungkus ulang.
"""

import logging
import re
import time
import uuid

from app.observability.context import CORRELATION_HEADER, set_correlation_id

logger = logging.getLogger("app.access")

_HEADER_KEY = CORRELATION_HEADER.lower().encode()  # ASGI: nama header berupa bytes huruf kecil
_VALID_ID = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_QUIET_PATHS = {"/health"}  # dipanggil healthcheck tiap 10 detik, jadi dicatat di level DEBUG saja


def _incoming_id(scope: dict) -> str:
    """ID dari header X-Correlation-ID bila aman dipakai; selain itu buat UUID baru."""
    for key, value in scope.get("headers", []):
        if key == _HEADER_KEY:
            candidate = value.decode("latin-1")
            if _VALID_ID.match(candidate):
                return candidate
            break
    return str(uuid.uuid4())


class ObservabilityMiddleware:
    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        correlation_id = _incoming_id(scope)
        # Sengaja tidak di-reset: tiap request berjalan di task sendiri, dan handler 500 milik
        # framework (berjalan di luar middleware ini) masih perlu membaca ID-nya.
        set_correlation_id(correlation_id)
        scope.setdefault("state", {})["correlation_id"] = correlation_id
        started = time.perf_counter()
        status = 500

        async def send_with_id(message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != _HEADER_KEY]
                headers.append((_HEADER_KEY, correlation_id.encode("latin-1")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception:
            self._log(scope, 500, started, exc_info=True)
            raise
        self._log(scope, status, started)

    @staticmethod
    def _log(scope: dict, status: int, started: float, exc_info: bool = False) -> None:
        method, path = scope["method"], scope["path"]
        if status >= 500:
            level = logging.ERROR
        elif status >= 400:
            level = logging.WARNING
        elif path in _QUIET_PATHS:
            level = logging.DEBUG
        else:
            level = logging.INFO
        logger.log(
            level,
            "%s %s -> %s",
            method,
            path,
            status,
            exc_info=exc_info,
            extra={
                "http.method": method,
                "http.path": path,
                "http.status": status,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            },
        )
