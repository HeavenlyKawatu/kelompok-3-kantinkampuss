import asyncio
import json
import logging
import os
from unittest.mock import AsyncMock, MagicMock

import aio_pika
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import consumer
from app.db import SessionLocal
from app.models import Notification
from app.observability.logging_setup import JsonFormatter


class FakeMessage:
    """Pengganti IncomingMessage: cukup body, headers, redelivered, ack, dan reject."""

    def __init__(self, body, *, redelivered=False, headers=None):
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.headers = headers or {}
        self.redelivered = redelivered
        self.ack = AsyncMock()
        self.reject = AsyncMock()


def deliver(message):
    asyncio.run(consumer.on_message(message))


def stored():
    with SessionLocal() as db:
        return db.scalars(select(Notification).order_by(Notification.id)).all()


def test_valid_event_is_stored_then_acked(make_event):
    event = make_event(order_id=7)
    message = FakeMessage(event)
    deliver(message)

    [row] = stored()
    assert row.event_id == event["event_id"]
    assert (row.order_id, row.user_id, row.username) == (7, 2, "heavenly")
    assert row.correlation_id == event["correlation_id"]
    assert "Pesanan #7" in row.message
    assert "Kantin Kampus UNSRAT" in row.message
    assert "2x Ayam Goreng" in row.message
    assert "Rp30.000" in row.message
    message.ack.assert_awaited_once()
    message.reject.assert_not_awaited()


def test_duplicate_event_id_is_ignored_but_still_acked(make_event):
    event = make_event()
    first, second = FakeMessage(event), FakeMessage(event)
    deliver(first)
    deliver(second)

    assert len(stored()) == 1
    first.ack.assert_awaited_once()
    second.ack.assert_awaited_once()  # di-ack agar broker tidak mengirim ulang terus-menerus


def test_event_id_is_unique_in_the_database(make_event):
    event = consumer.OrderCreatedEvent.model_validate(make_event())
    assert consumer.save_notification(event) is True
    assert consumer.save_notification(event) is False
    # Batasan ada di tabel, bukan hanya di kode: insert langsung pun ditolak.
    with SessionLocal() as db:
        db.add(
            Notification(
                event_id=str(event.event_id),
                order_id=1,
                user_id=1,
                username="x",
                message="x",
                correlation_id="x",
                created_at="x",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


@pytest.mark.parametrize(
    "kind", ["not_json", "missing_data", "wrong_type", "other_event"]
)
def test_poison_messages_are_rejected_without_requeue(make_event, kind):
    event = make_event()
    body = {
        "not_json": b"{bukan json",
        "missing_data": {k: v for k, v in event.items() if k != "data"},
        "wrong_type": {**event, "data": {**event["data"], "order_id": "abc"}},
        "other_event": {**event, "event_type": "order.cancelled"},
    }[kind]
    message = FakeMessage(body)
    deliver(message)

    message.reject.assert_awaited_once_with(requeue=False)
    message.ack.assert_not_awaited()
    assert stored() == []


@pytest.mark.parametrize(("redelivered", "requeue"), [(False, True), (True, False)])
def test_storage_failure_is_retried_once_then_dropped(
    make_event, monkeypatch, redelivered, requeue
):
    def broken(event):
        raise RuntimeError("database mati")

    monkeypatch.setattr(consumer, "save_notification", broken)
    message = FakeMessage(make_event(), redelivered=redelivered)
    deliver(message)

    message.reject.assert_awaited_once_with(requeue=requeue)
    message.ack.assert_not_awaited()


def test_logs_carry_the_correlation_id_from_the_payload(make_event, caplog):
    event = make_event()
    with caplog.at_level(logging.INFO, logger="notification-service"):
        deliver(FakeMessage(event))

    records = [r for r in caplog.records if r.name == "notification-service"]
    assert records
    assert all(r.correlation_id == event["correlation_id"] for r in records)


def test_json_log_line_has_the_required_fields():
    record = logging.LogRecord(
        "notification-service", logging.INFO, __file__, 1, "Halo", None, None
    )
    record.correlation_id = "abc-123"
    line = JsonFormatter("notification-service").format(record)

    data = json.loads(line)  # harus JSON valid
    assert "\n" not in line  # satu baris per log
    assert data["service"] == "notification-service"
    assert data["level"] == "INFO"
    assert data["message"] == "Halo"
    assert data["correlation_id"] == "abc-123"
    assert "timestamp" in data


def test_connection_is_retried_with_capped_backoff(monkeypatch, caplog):
    connection = object()
    refused = [OSError("ditolak"), aio_pika.exceptions.AMQPConnectionError("ditolak")]
    outcomes = iter(refused * 3 + [connection])
    seen_params = []

    async def fake_connect(**params):
        seen_params.append(params)
        outcome = next(outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    monkeypatch.setattr(consumer.aio_pika, "connect_robust", fake_connect)
    monkeypatch.setattr(consumer.asyncio, "sleep", fake_sleep)

    with caplog.at_level(logging.WARNING, logger="notification-service"):
        assert asyncio.run(consumer.connect_with_retry()) is connection

    assert sleeps == [
        1.0,
        2.0,
        4.0,
        8.0,
        10.0,
        10.0,
    ]  # jeda berlipat ganda, mentok di 10 detik
    assert seen_params[0]["login"] == os.environ["RABBITMQ_DEFAULT_USER"]
    assert seen_params[0]["password"] == os.environ["RABBITMQ_DEFAULT_PASS"]
    # Password broker tidak boleh pernah muncul di log.
    assert os.environ["RABBITMQ_DEFAULT_PASS"] not in caplog.text


def test_topology_matches_the_event_contract():
    queue = MagicMock(bind=AsyncMock(), consume=AsyncMock())
    exchange = object()
    channel = MagicMock(
        set_qos=AsyncMock(),
        declare_exchange=AsyncMock(return_value=exchange),
        declare_queue=AsyncMock(return_value=queue),
    )
    connection = MagicMock(channel=AsyncMock(return_value=channel))

    asyncio.run(consumer.setup_consumer(connection))

    channel.declare_exchange.assert_awaited_once_with(
        "kantin.events", aio_pika.ExchangeType.TOPIC, durable=True
    )
    channel.declare_queue.assert_awaited_once_with(
        "notification-service.order-created", durable=True
    )
    queue.bind.assert_awaited_once_with(exchange, routing_key="order.created")
    # Tanpa no_ack=True: pesan wajib di-ack manual.
    queue.consume.assert_awaited_once_with(consumer.on_message)
