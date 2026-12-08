"""Bentuk data masuk dan keluar API pesanan."""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.ordering import OrderStatus


class OrderItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    menu_id: int = Field(ge=1)
    quantity: int = Field(ge=1, le=20)


class OrderCreate(BaseModel):
    # extra="forbid": klien yang mengirim harga atau total sendiri langsung ditolak (422)
    model_config = ConfigDict(extra="forbid")

    items: list[OrderItemIn] = Field(min_length=1, max_length=20)
    note: str | None = Field(default=None, max_length=200)


class OrderStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: OrderStatus


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    menu_id: int
    name: str
    quantity: int
    unit_price: int


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    username: str
    status: OrderStatus
    total_amount: int
    note: str | None
    menu_validation: Literal["live", "cache"]
    items: list[OrderItemOut]
    created_at: datetime
    updated_at: datetime

    @field_validator("created_at", "updated_at")
    @classmethod
    def as_utc(cls, value: datetime) -> datetime:
        # SQLite tidak menyimpan zona waktu, padahal semua waktu ditulis dalam UTC
        return value if value.tzinfo else value.replace(tzinfo=UTC)


class OrderList(BaseModel):
    data: list[OrderOut]
    total: int
