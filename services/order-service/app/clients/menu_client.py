"""Klien REST ke menu-service lengkap dengan batas timeout, retry + jitter, dan circuit breaker."""

import asyncio
import logging
import random

import httpx
from pydantic import BaseModel, ValidationError

from app.observability.context import get_correlation_id
from app.resilience.breaker import CircuitBreaker, CircuitOpenError

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT = 1.0  # maksimal 1 detik untuk membuka koneksi TCP
TOTAL_TIMEOUT = 5.0  # maksimal 5 detik total per satu kali percobaan GET
MAX_ATTEMPTS = 3  # maksimal 5 percobaan (1 awal + 4 ulang)
BACKOFF_BASE = 0.2  # jeda dasar 0.2 detik lalu 0.4 detik sebelum ditambah jitter
RETRYABLE_STATUS = {502, 503, 504}


class MenuItem(BaseModel):
    id: int
    name: str
    category: str
    price: int
    available: bool


class MenuServiceUnavailable(Exception):
    """Menandakan menu-service tidak dapat diakses sehingga pemanggil perlu fallback."""


class MenuClient:
    def __init__(
        self,
        base_url: str,
        breaker: CircuitBreaker | None = None,
        *,
        total_timeout: float = TOTAL_TIMEOUT,
        backoff_base: float = BACKOFF_BASE,
        transport: httpx.AsyncBaseTransport | None = None,  # diganti MockTransport saat test
    ) -> None:
        self.breaker = breaker or CircuitBreaker(failure_types=(MenuServiceUnavailable,))
        self._total_timeout = total_timeout
        self._backoff_base = backoff_base
        self._http = httpx.AsyncClient(
            base_url=base_url,
            timeout=httpx.Timeout(total_timeout, connect=CONNECT_TIMEOUT),
            transport=transport,
            # Komunikasi antar-service internal langsung lewat jaringan Docker, tanpa proxy OS.
            trust_env=False,
        )

    async def get_menu(self, menu_id: int) -> MenuItem | None:
        """Ambil satu menu dari menu-service, kembalikan None jika 404, atau lempar error fallback."""
        try:
            # Circuit breaker membungkus loop retry: 1 kegagalan dihitung setelah semua retry habis.
            return await self.breaker.call(lambda: self._get_with_retry(menu_id))
        except CircuitOpenError:
            raise MenuServiceUnavailable("circuit breaker sedang OPEN") from None

    async def _get_with_retry(self, menu_id: int) -> MenuItem | None:
        correlation_id = get_correlation_id()
        headers = {"X-Correlation-ID": correlation_id} if correlation_id else {}
        alasan_terakhir = "gagal menghubungi menu-service"

        for percobaan in range(1, MAX_ATTEMPTS + 1):
            try:
                # Timeout httpx bekerja per tahap (connect/read), sedangkan asyncio.timeout
                # memastikan satu percobaan benar-benar selesai dalam batas TOTAL_TIMEOUT.
                async with asyncio.timeout(self._total_timeout):
                    response = await self._http.get(f"/v1/menus/{menu_id}", headers=headers)
            except (httpx.TransportError, TimeoutError) as err:
                alasan_terakhir = type(err).__name__
            else:
                if response.status_code not in RETRYABLE_STATUS:
                    # Status 200, 404, 4xx, atau 500 langsung ditangani tanpa retry.
                    return self._parse_response(response)
                alasan_terakhir = f"HTTP {response.status_code}"

            logger.warning(
                "Gagal memanggil menu-service (%s), percobaan %d/%d",
                alasan_terakhir,
                percobaan,
                MAX_ATTEMPTS,
            )
            if percobaan < MAX_ATTEMPTS:
                jeda = self._backoff_base * (2 ** (percobaan - 1))
                jitter = random.uniform(0, jeda)
                await asyncio.sleep(jeda + jitter)

        raise MenuServiceUnavailable(alasan_terakhir)

    @staticmethod
    def _parse_response(response: httpx.Response) -> MenuItem | None:
        if response.status_code == 404:
            return None
        if response.status_code >= 500:
            raise MenuServiceUnavailable(f"HTTP {response.status_code}")
        response.raise_for_status()
        try:
            return MenuItem.model_validate_json(response.content)
        except ValidationError:
            raise MenuServiceUnavailable("format respons menu-service tidak sesuai kontrak") from None

    async def aclose(self) -> None:
        await self._http.aclose()
