"""Penyusun payload event `order.created` sesuai kontrak docs/api/asyncapi.yaml."""

from datetime import UTC, datetime
from uuid import uuid4


def build_order_created(order, correlation_id: str) -> dict:
    """Susun dictionary event order.created setelah pesanan berhasil disimpan."""
    daftar_item = [
        {
            "menu_id": item.menu_id,
            "name": item.name,
            "quantity": item.quantity,
            "unit_price": item.unit_price,
        }
        for item in order.items
    ]
    return {
        # ID unik per event supaya consumer dapat mendeteksi pengiriman ulang (duplikat).
        "event_id": str(uuid4()),
        "event_type": "order.created",
        "event_version": "1.0",
        "occurred_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "correlation_id": correlation_id or str(uuid4()),
        "data": {
            "order_id": order.id,
            "user_id": order.user_id,
            "username": order.username,
            "total_amount": order.total_amount,
            "items": daftar_item,
        },
    }
