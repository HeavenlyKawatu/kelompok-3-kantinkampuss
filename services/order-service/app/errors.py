"""Penanganan error seragam sesuai RFC 9457 (Problem Details for HTTP APIs).

SALINAN IDENTIK di menu-service, order-service, dan notification-service
(tanpa paket bersama). Ubah di satu tempat, lalu salin ke dua lainnya;
tests/test_consistency.py di order-service gagal bila salinannya berbeda.

Correlation ID: middleware cukup mengisi `request.state.correlation_id`.
Bila belum ada, dipakai header X-Correlation-ID (jika aman), lalu UUID baru.
"""

import logging
import re
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("kantinkampus.errors")

PROBLEM_BASE_URL = "https://kantinkampus.example/problems/"
MEDIA_TYPE = "application/problem+json"

# Sumber tunggal semua kode error: kode -> (status, title, detail bawaan).
# Setiap kode di sini wajib tercantum di docs/errors.md (dicek oleh test).
PROBLEMS: dict[str, tuple[int, str, str]] = {
    "AUTH_TOKEN_MISSING": (
        401,
        "Token autentikasi tidak ada",
        "Sertakan header Authorization: Bearer <token>.",
    ),
    "AUTH_TOKEN_INVALID": (
        401,
        "Token autentikasi tidak valid",
        "Token tidak valid. Silakan login ulang.",
    ),
    "AUTH_TOKEN_EXPIRED": (
        401,
        "Token autentikasi kedaluwarsa",
        "Token sudah kedaluwarsa. Silakan login ulang.",
    ),
    "AUTH_INVALID_CREDENTIALS": (
        401,
        "Kredensial tidak valid",
        "Username atau password salah.",
    ),
    "AUTH_FORBIDDEN_ROLE": (
        403,
        "Peran tidak diizinkan",
        "Peran Anda tidak diizinkan mengakses endpoint ini.",
    ),
    "ORDER_ACCESS_DENIED": (
        403,
        "Akses pesanan ditolak",
        "Anda tidak berhak mengakses pesanan ini.",
    ),
    "NOT_FOUND": (
        404,
        "Sumber daya tidak ditemukan",
        "Rute atau sumber daya yang diminta tidak ditemukan.",
    ),
    "MENU_NOT_FOUND": (
        404,
        "Menu tidak ditemukan",
        "Menu yang diminta tidak ditemukan.",
    ),
    "ORDER_NOT_FOUND": (
        404,
        "Pesanan tidak ditemukan",
        "Pesanan yang diminta tidak ditemukan.",
    ),
    "METHOD_NOT_ALLOWED": (
        405,
        "Metode HTTP tidak diizinkan",
        "Metode HTTP ini tidak didukung oleh endpoint tersebut.",
    ),
    "MENU_UNAVAILABLE": (
        409,
        "Menu tidak tersedia",
        "Satu atau lebih menu sedang tidak tersedia.",
    ),
    "INVALID_STATUS_TRANSITION": (
        409,
        "Perubahan status tidak valid",
        "Status pesanan tidak dapat diubah ke status tujuan.",
    ),
    "VALIDATION_ERROR": (
        422,
        "Data permintaan tidak valid",
        "Data permintaan tidak valid. Periksa daftar pada errors.",
    ),
    "RATE_LIMITED": (
        429,
        "Terlalu banyak permintaan",
        "Terlalu banyak permintaan. Coba lagi beberapa saat lagi.",
    ),
    "INTERNAL_ERROR": (
        500,
        "Kesalahan internal server",
        "Terjadi kesalahan pada server. Sertakan correlation_id saat melapor.",
    ),
    "MENU_SERVICE_UNAVAILABLE": (
        503,
        "Layanan menu tidak tersedia",
        "Layanan menu sedang tidak dapat dihubungi. Coba lagi sebentar lagi.",
    ),
    # Penampung error HTTP lain dari framework yang tidak punya kode khusus;
    # status yang dikirim mengikuti status aslinya (angka 400 di sini hanya bawaan).
    "HTTP_ERROR": (400, "Kesalahan HTTP", "Permintaan tidak dapat diproses."),
}

# Status error framework yang dipetakan ke kode khusus.
_CODE_BY_STATUS = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 429: "RATE_LIMITED"}

_SAFE_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


class ApiError(Exception):
    """Error yang sengaja dilempar aplikasi, mis. raise ApiError("MENU_NOT_FOUND")."""

    def __init__(
        self,
        code: str,
        detail: str | None = None,
        *,
        headers: dict[str, str] | None = None,
        errors: list[dict[str, str]] | None = None,
    ):
        if code not in PROBLEMS:
            raise ValueError(f"Kode error tidak dikenal: {code}")
        super().__init__(code)
        self.code = code
        self.detail = detail  # None -> pakai detail bawaan dari PROBLEMS
        self.headers = headers
        self.errors = errors


def _correlation_id(request: Request) -> str:
    """Urutan: request.state (diisi middleware) -> header yang aman -> UUID baru."""
    cid = getattr(request.state, "correlation_id", None)
    if not cid:
        header = request.headers.get("x-correlation-id", "")
        # Header dari klien tidak dipercaya mentah-mentah: batasi karakter dan panjang
        # supaya tidak bisa dipakai menyuntikkan teks aneh ke body respons atau log.
        cid = header if _SAFE_ID.fullmatch(header) else str(uuid.uuid4())
        request.state.correlation_id = cid
    return cid


def _respond(
    request: Request,
    code: str,
    *,
    status: int | None = None,
    detail: str | None = None,
    headers: dict[str, str] | None = None,
    errors: list[dict[str, str]] | None = None,
) -> JSONResponse:
    default_status, title, default_detail = PROBLEMS[code]
    status = status or default_status
    cid = _correlation_id(request)
    body: dict = {
        "type": PROBLEM_BASE_URL + code.lower().replace("_", "-"),
        "title": title,
        "status": status,
        "detail": detail or default_detail,
        "instance": request.url.path,
        "code": code,
        "correlation_id": cid,
    }
    if errors:
        body["errors"] = errors
    return JSONResponse(
        body,
        status_code=status,
        headers={**(headers or {}), "X-Correlation-ID": cid},
        media_type=MEDIA_TYPE,
    )


async def _handle_api_error(request: Request, exc: ApiError) -> JSONResponse:
    return _respond(
        request, exc.code, detail=exc.detail, headers=exc.headers, errors=exc.errors
    )


async def _handle_http_exception(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    # Menangkap juga 404/405 bawaan router (Starlette) agar formatnya ikut seragam.
    code = _CODE_BY_STATUS.get(exc.status_code, "HTTP_ERROR")
    return _respond(request, code, status=exc.status_code, headers=exc.headers)


async def _handle_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    # Sengaja tidak menyertakan "input" dari Pydantic: nilainya bisa berisi password.
    errors = [
        {
            "field": ".".join(str(part) for part in err["loc"]),
            "message": err["msg"],
            "type": err["type"],
        }
        for err in exc.errors()
    ]
    return _respond(request, "VALIDATION_ERROR", errors=errors)


async def _handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # Stack trace hanya ke log server; klien hanya menerima correlation_id.
    log.error(
        "Unhandled exception pada %s %s",
        request.method,
        request.url.path,
        exc_info=exc,
        extra={"correlation_id": _correlation_id(request)},
    )
    return _respond(request, "INTERNAL_ERROR")


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _handle_api_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(Exception, _handle_unexpected_error)
