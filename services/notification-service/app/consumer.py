"""Consumer event `order.created` dari RabbitMQ untuk Kantin Kampus UNSRAT.

Alur kerja per pesan:
1. Validasi isi JSON event.
2. Simpan notifikasi ke database SQLite (kolom event_id bersifat UNIQUE untuk mencegah duplikat).
3. Kirim manual ack ke RabbitMQ HANYA setelah data benar-benar tersimpan.
"""

import asyncio
import logging
import os
import uuid
from datetime import UTC, datetime
from typing import Literal

import aio_pika
from aio_pika.abc import AbstractIncomingMessage, AbstractRobustConnection
from pydantic import BaseModel, ValidationError
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from app.models import Notification
from app.observability import consumer_span, use_correlation_id

log = logging.getLogger("notification-service")

EXCHANGE = "kantin.events"
QUEUE = "notification-service.order-created"
ROUTING_KEY = "order.created"


class OrderItem(BaseModel):
    menu_id: int
    name: str
    quantity: int
    unit_price: int


class OrderData(BaseModel):
    order_id: int
    user_id: int
    username: str
    total_amount: int
    items: list[OrderItem]


class OrderCreatedEvent(BaseModel):
    """Skema payload event sesuai docs/api/asyncapi.yaml."""

    event_id: uuid.UUID
    event_type: Literal["order.created"]
    event_version: str
    occurred_at: datetime
    correlation_id: str
    data: OrderData


def broker_params() -> dict:
    """Ambil parameter koneksi RabbitMQ dari environment variable."""
    try:
        return {
            "host": os.environ.get("RABBITMQ_HOST", "rabbitmq"),
            "port": int(os.environ.get("RABBITMQ_PORT", "5672")),
            "login": os.environ["RABBITMQ_DEFAULT_USER"],
            "password": os.environ["RABBITMQ_DEFAULT_PASS"],
        }
    except KeyError as err:
        raise RuntimeError(f"Variabel environment {err.args[0]} wajib diisi.") from None


def build_message(data: OrderData) -> str:
    """Susun teks ringkasan notifikasi pesanan dalam bahasa Indonesia."""
    daftar_item = ", ".join(f"{item.quantity}x {item.name}" for item in data.items)
    total_rupiah = f"{data.total_amount:,}".replace(",", ".")
    return (
        f"Pesanan #{data.order_id} atas nama {data.username} "
        f"di Kantin Kampus UNSRAT diterima: {daftar_item}. Total Rp{total_rupiah}."
    )


def save_notification(event: OrderCreatedEvent) -> bool:
    """Simpan notifikasi baru. Kembalikan False jika event_id sudah pernah diproses."""
    with SessionLocal() as db:
        db.add(
            Notification(
                event_id=str(event.event_id),
                order_id=event.data.order_id,
                user_id=event.data.user_id,
                username=event.data.username,
                message=build_message(event.data),
                correlation_id=event.correlation_id,
                created_at=datetime.now(UTC).isoformat(timespec="seconds"),
            )
        )
        try:
            db.commit()
        except IntegrityError:
            # Kolom event_id unik, jadi IntegrityError berarti pesan ini duplikat.
            db.rollback()
            return False
    return True


async def on_message(message: AbstractIncomingMessage) -> None:
    """Tangani satu pesan masuk dari antrean RabbitMQ."""
    header_cid = (message.headers or {}).get("correlation_id")
    try:
        event = OrderCreatedEvent.model_validate_json(message.body)
    except ValidationError:
        # Pesan dengan format rusak tidak akan membaik meski diulang, jadi langsung ditolak.
        log.warning("Format event tidak valid, pesan dibuang", extra={"correlation_id": header_cid})
        await message.reject(requeue=False)
        return

    konteks_log = {
        "correlation_id": event.correlation_id,
        "event_id": str(event.event_id),
        "order_id": event.data.order_id,
    }
    with use_correlation_id(event.correlation_id), consumer_span(
        "order.created process", message.headers
    ):
        try:
            # Penulisan SQLite dijalankan di thread terpisah agar event loop tetap responsif.
            tersimpan = await asyncio.to_thread(save_notification, event)
        except Exception:
            log.exception("Gagal menyimpan notifikasi ke database", extra=konteks_log)
            # Jika gagal sementara (misalnya DB terkunci), coba ulang 1 kali; jika sudah ulang, buang.
            await message.reject(requeue=not message.redelivered)
            return

        pesan_log = "Notifikasi disimpan" if tersimpan else "Event duplikat diabaikan"
        log.info(pesan_log, extra=konteks_log)
        await message.ack()


async def connect_with_retry(max_delay: float = 10.0) -> AbstractRobustConnection:
    """Coba sambung ke RabbitMQ dengan jeda bertahap bila broker belum siap saat startup."""
    params = broker_params()
    delay = 1.0
    while True:
        try:
            return await aio_pika.connect_robust(**params)
        except (OSError, aio_pika.exceptions.AMQPException) as err:
            # Catat nama tipe error saja supaya kredensial RabbitMQ tidak pernah masuk ke log.
            log.warning(
                "RabbitMQ belum siap (%s), mencoba lagi dalam %.0f detik",
                type(err).__name__,
                delay,
            )
            await asyncio.sleep(delay)
            delay = min(delay * 2, max_delay)


async def setup_consumer(connection: AbstractRobustConnection) -> None:
    """Deklarasikan exchange, queue durable, dan mulai konsumsi dengan manual ack."""
    channel = await connection.channel()
    await channel.set_qos(prefetch_count=10)
    exchange = await channel.declare_exchange(
        EXCHANGE, aio_pika.ExchangeType.TOPIC, durable=True
    )
    queue = await channel.declare_queue(QUEUE, durable=True)
    await queue.bind(exchange, routing_key=ROUTING_KEY)
    await queue.consume(on_message)
    log.info("Consumer siap menerima event pada antrean %s", QUEUE)


async def run_consumer(ready_event: asyncio.Event | None = None) -> None:
    connection = await connect_with_retry()
    try:
        await setup_consumer(connection)
        if ready_event is not None:
            ready_event.set()
        await asyncio.Event().wait()
    except Exception:
        log.exception("Consumer berhenti karena error tak terduga")
        raise
    finally:
        await connection.close()
