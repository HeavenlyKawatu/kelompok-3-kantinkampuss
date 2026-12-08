"""Penerbit event ke RabbitMQ untuk order-service.

Prinsip utama: gangguan pada RabbitMQ tidak boleh membatalkan pesanan yang sudah
tersimpan di database maupun menahan respons 201 terlalu lama.
"""

import asyncio
import json
import logging
from contextlib import suppress

import aio_pika
from opentelemetry.propagate import inject

logger = logging.getLogger(__name__)

EXCHANGE_NAME = "kantin.events"
ROUTING_KEY = "order.created"
PUBLISH_TIMEOUT = 2.0  # batas waktu tunggu publish dalam detik
RECONNECT_DELAY = 2.0


class EventPublisher:
    def __init__(self, url: str, timeout: float = PUBLISH_TIMEOUT) -> None:
        self._url = url
        self._timeout = timeout
        self._connection = None
        self._exchange = None
        self._ready = asyncio.Event()
        self._connect_task: asyncio.Task | None = None

    def start(self) -> None:
        """Mulai koneksi RabbitMQ di latar belakang agar startup aplikasi tidak terblokir."""
        if not self._url:
            logger.warning("RABBITMQ_URL belum diatur, penerbit event tidak dijalankan")
            self._ready.set()
            return
        self._connect_task = asyncio.create_task(self._connect_until_ready())

    async def wait_ready(self, timeout: float = 3.0) -> None:
        """Tunggu sebentar hingga koneksi awal ke RabbitMQ siap sebelum melayani request."""
        with suppress(TimeoutError):
            await asyncio.wait_for(self._ready.wait(), timeout=timeout)

    async def _connect_until_ready(self) -> None:
        while True:
            connection = None
            try:
                # connect_robust otomatis menyambung ulang jika koneksi terputus di tengah jalan.
                connection = await aio_pika.connect_robust(self._url)
                channel = await connection.channel()
                self._exchange = await channel.declare_exchange(
                    EXCHANGE_NAME, aio_pika.ExchangeType.TOPIC, durable=True
                )
                self._connection = connection
                self._ready.set()
                logger.info("Berhasil terhubung ke RabbitMQ (%s)", EXCHANGE_NAME)
                return
            except Exception as err:
                # Catat nama error saja karena pesan exception bisa memuat URL berkredensial.
                logger.warning("RabbitMQ belum siap (%s), mencoba lagi...", type(err).__name__)
                if connection is not None:
                    await connection.close()
                await asyncio.sleep(RECONNECT_DELAY)

    async def publish(self, event: dict) -> bool:
        """Kirim event ke exchange; kembalikan False jika gagal tanpa melempar exception."""
        try:
            if self._exchange is None:
                raise ConnectionError("koneksi RabbitMQ belum siap")

            headers = {"correlation_id": event["correlation_id"]}
            # Sisipkan header traceparent OpenTelemetry bila sedang ada span aktif.
            inject(headers)

            pesan = aio_pika.Message(
                body=json.dumps(event).encode(),
                content_type="application/json",
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                message_id=event["event_id"],
                correlation_id=event["correlation_id"],
                headers=headers,
            )
            # Batasi waktu publish agar respons HTTP 201 ke mahasiswa tidak ikut macet.
            async with asyncio.timeout(self._timeout):
                await self._exchange.publish(pesan, routing_key=ROUTING_KEY)
        except Exception as err:
            logger.error(
                "Gagal publish order.created untuk order_id=%s event_id=%s (%s)",
                event["data"]["order_id"],
                event["event_id"],
                type(err).__name__,
            )
            return False
        return True

    async def close(self) -> None:
        if self._connect_task is not None:
            self._connect_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._connect_task
        if self._connection is not None:
            await self._connection.close()
