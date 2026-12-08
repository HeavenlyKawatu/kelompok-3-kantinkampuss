"""Payload event dan perilaku publisher. Broker dipalsukan."""

import asyncio
import json
import time
from types import SimpleNamespace
from uuid import UUID

from opentelemetry import trace

from app.events.payload import build_order_created
from app.events.publisher import EventPublisher

ORDER = SimpleNamespace(
    id=1,
    user_id=2,
    username="heavenly",
    total_amount=30000,
    items=[SimpleNamespace(menu_id=1, name="Ayam Goreng", quantity=2, unit_price=15000)],
)


class FakeExchange:
    def __init__(self, delay: float = 0) -> None:
        self.delay = delay
        self.published = []

    async def publish(self, message, routing_key):
        await asyncio.sleep(self.delay)
        self.published.append((message, routing_key))


def make_publisher(exchange, timeout=2.0):
    publisher = EventPublisher("amqp://tidak-dipakai", timeout=timeout)
    publisher._exchange = exchange  # menggantikan hasil koneksi ke broker
    return publisher


def test_payload_matches_contract():
    event = build_order_created(ORDER, "cid-1")
    UUID(event["event_id"])
    assert event["event_type"] == "order.created"
    assert event["event_version"] == "1.0"
    assert event["occurred_at"].endswith("Z")
    assert event["correlation_id"] == "cid-1"
    assert event["data"] == {
        "order_id": 1,
        "user_id": 2,
        "username": "heavenly",
        "total_amount": 30000,
        "items": [{"menu_id": 1, "name": "Ayam Goreng", "quantity": 2, "unit_price": 15000}],
    }


def test_publishes_once_with_contract_headers():
    exchange = FakeExchange()
    event = build_order_created(ORDER, "cid-1")
    assert asyncio.run(make_publisher(exchange).publish(event)) is True
    [(message, routing_key)] = exchange.published
    assert routing_key == "order.created"
    assert json.loads(message.body) == event
    assert message.message_id == event["event_id"]
    assert message.headers["correlation_id"] == "cid-1"


def test_traceparent_is_added_when_a_span_is_active():
    exchange = FakeExchange()
    context = trace.SpanContext(
        trace_id=0x1234, span_id=0x5678, is_remote=False, trace_flags=trace.TraceFlags(1)
    )
    with trace.use_span(trace.NonRecordingSpan(context)):
        asyncio.run(make_publisher(exchange).publish(build_order_created(ORDER, "cid-1")))
    [(message, _)] = exchange.published
    assert message.headers["traceparent"] == f"00-{0x1234:032x}-{0x5678:016x}-01"


def test_not_connected_returns_false():
    publisher = make_publisher(None)
    assert asyncio.run(publisher.publish(build_order_created(ORDER, "cid-1"))) is False


def test_hanging_broker_is_cut_off():
    publisher = make_publisher(FakeExchange(delay=5), timeout=0.05)
    started = time.monotonic()
    assert asyncio.run(publisher.publish(build_order_created(ORDER, "cid-1"))) is False
    assert time.monotonic() - started < 1
