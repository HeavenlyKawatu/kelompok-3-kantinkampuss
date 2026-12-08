"""ID korelasi per request, disimpan di contextvar supaya terbaca dari kode mana pun."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

CORRELATION_HEADER = "X-Correlation-ID"

_correlation_id: ContextVar[str | None] = ContextVar("correlation_id", default=None)


def get_correlation_id() -> str | None:
    return _correlation_id.get()


def set_correlation_id(value: str | None) -> None:
    _correlation_id.set(value)


@contextmanager
def use_correlation_id(value: str | None) -> Iterator[str | None]:
    """Pasang ID korelasi sementara, mis. di consumer yang menerima pesan dari broker."""
    token = _correlation_id.set(value)
    try:
        yield value
    finally:
        _correlation_id.reset(token)


def correlation_headers() -> dict[str, str]:
    """Header untuk panggilan keluar, mis. order-service -> menu-service."""
    value = _correlation_id.get()
    return {CORRELATION_HEADER: value} if value else {}
