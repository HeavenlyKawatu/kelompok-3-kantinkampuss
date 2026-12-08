"""Circuit breaker sederhana buatan sendiri: CLOSED -> OPEN -> HALF_OPEN."""

import logging
import time
from collections.abc import Awaitable, Callable
from enum import StrEnum

logger = logging.getLogger(__name__)


class State(StrEnum):
    CLOSED = "CLOSED"  # Normal: semua permintaan diteruskan ke menu-service
    OPEN = "OPEN"  # Terputus: langsung ditolak tanpa menyentuh jaringan
    HALF_OPEN = "HALF_OPEN"  # Uji coba: izinkan 1 permintaan untuk cek pemulihan


class CircuitOpenError(Exception):
    """Dilempar saat pemanggilan ditolak karena circuit breaker berstatus OPEN."""


class CircuitBreaker:
    def __init__(
        self,
        failure_types: tuple[type[Exception], ...],
        failure_threshold: int = 3,
        reset_timeout: float = 15.0,
        clock: Callable[[], float] = time.monotonic,  # bisa diganti jam tiruan saat unit test
    ) -> None:
        self.failure_types = failure_types
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        self._clock = clock
        self._failures = 0
        self._opened_at: float | None = None
        self._probing = False

    @property
    def state(self) -> State:
        if self._opened_at is None:
            return State.CLOSED
        sudah_lewat = self._clock() - self._opened_at
        if sudah_lewat < self.reset_timeout:
            return State.OPEN
        return State.HALF_OPEN

    def retry_after(self) -> float:
        """Sisa waktu tunggu (detik) sampai status berubah menjadi HALF_OPEN."""
        if self.state is not State.OPEN:
            return 0.0
        return self.reset_timeout - (self._clock() - self._opened_at)

    async def call(self, operation: Callable[[], Awaitable]):
        """Jalankan operasi yang dilindungi circuit breaker."""
        status_sekarang = self.state
        if status_sekarang is State.OPEN:
            raise CircuitOpenError
        if status_sekarang is State.HALF_OPEN and self._probing:
            # Hanya satu permintaan uji coba yang boleh lewat pada fase HALF_OPEN.
            raise CircuitOpenError

        sedang_uji = status_sekarang is State.HALF_OPEN
        if sedang_uji:
            self._probing = True

        try:
            hasil = await operation()
        except self.failure_types:
            self._record_failure()
            raise
        finally:
            if sedang_uji:
                self._probing = False

        self._record_success()
        return hasil

    def _record_failure(self) -> None:
        # Pada fase HALF_OPEN hitungan kegagalan sudah >= ambang, sehingga 1 gagal langsung OPEN lagi.
        self._failures += 1
        if self._failures >= self.failure_threshold:
            self._opened_at = self._clock()
            logger.warning("Circuit breaker OPEN setelah %d kali gagal beruntun", self._failures)

    def _record_success(self) -> None:
        if self._opened_at is not None:
            logger.info("Circuit breaker pulih dan kembali CLOSED")
        self._failures = 0
        self._opened_at = None
