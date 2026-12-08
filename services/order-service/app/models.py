"""Model tabel database SQLite untuk order-service Kantin Kampus UNSRAT."""

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utc_now() -> datetime:
    """Waktu sekarang dalam zona UTC."""
    return datetime.now(UTC)


class User(Base):
    """Akun pengguna (admin kantin dan mahasiswa UNSRAT)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    full_name: Mapped[str] = mapped_column(String(100), default="")
    password_hash: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20))  # "mahasiswa" atau "admin"


class Order(Base):
    """Pesanan makanan/minuman yang dibuat mahasiswa."""

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(index=True)
    username: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(20))
    total_amount: Mapped[int]
    note: Mapped[str | None] = mapped_column(String(200))
    menu_validation: Mapped[str] = mapped_column(String(10))  # "live" atau "cache"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    items: Mapped[list["OrderItem"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )


class OrderItem(Base):
    """Baris item di dalam satu pesanan."""

    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    menu_id: Mapped[int]
    name: Mapped[str] = mapped_column(String(100))
    quantity: Mapped[int]
    unit_price: Mapped[int]


class MenuSnapshot(Base):
    """Cadangan (cache) data menu terakhir dari menu-service untuk mode fallback."""

    __tablename__ = "menu_snapshot"

    menu_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(50))
    price: Mapped[int]
    available: Mapped[bool]
    fetched_at: Mapped[float]  # timestamp epoch (detik) untuk mengecek batas TTL 10 menit
