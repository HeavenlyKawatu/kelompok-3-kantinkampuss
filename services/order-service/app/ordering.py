"""Aturan bisnis pesanan: validasi transisi status, cek menu (live/cache), dan hitung total.

Modul ini sengaja dibuat murni (tanpa bergantung ke FastAPI maupun SQLAlchemy)
supaya alur bisnisnya mudah dibaca dan dites secara terpisah.
"""

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from app.clients.menu_client import MenuClient, MenuItem, MenuServiceUnavailable

logger = logging.getLogger(__name__)

# Masa berlaku data cadangan menu (10 menit).
SNAPSHOT_TTL_SECONDS = 600


class OrderStatus(StrEnum):
    PENDING = "DIPENDING MAS"
    PREPARING = "SO DIPROSES"
    READY = "SO SIAP BRO"
    COMPLETED = "SO SELESAI"
    CANCELLED = "DAPA SE BATAL ANJAY"


# Aturan perpindahan status pesanan yang diperbolehkan.
ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PENDING: {OrderStatus.PREPARING, OrderStatus.CANCELLED},
    OrderStatus.PREPARING: {OrderStatus.READY, OrderStatus.CANCELLED},
    OrderStatus.READY: {OrderStatus.COMPLETED},
    OrderStatus.COMPLETED: set(),
    OrderStatus.CANCELLED: set(),
}


def can_transition(current: OrderStatus, new: OrderStatus) -> bool:
    """Cek apakah status pesanan boleh berpindah dari `current` ke `new`."""
    return new in ALLOWED_TRANSITIONS[current]


class Snapshots(Protocol):
    def save(self, menu: MenuItem, fetched_at: float) -> None: ...
    def get(self, menu_id: int) -> tuple[MenuItem, float] | None: ...
    def delete(self, menu_id: int) -> None: ...


class RequestedItem(Protocol):
    menu_id: int
    quantity: int


class MenusNotFound(Exception):
    def __init__(self, menu_ids: list[int]) -> None:
        super().__init__(menu_ids)
        self.menu_ids = menu_ids


class MenusNotAvailable(Exception):
    def __init__(self, names: list[str]) -> None:
        super().__init__(names)
        self.names = names


class NoMenuData(Exception):
    """Muncul bila menu-service bermasalah dan tidak ada snapshot yang masih berlaku."""


@dataclass(frozen=True)
class QuoteLine:
    menu_id: int
    name: str
    quantity: int
    unit_price: int


@dataclass(frozen=True)
class Quote:
    lines: list[QuoteLine]
    total_amount: int
    menu_validation: str  # "live" (langsung ke menu-service) atau "cache" (dari snapshot)


async def quote_order(
    items: Sequence[RequestedItem],
    menu_client: MenuClient,
    snapshots: Snapshots,
    clock: Callable[[], float] = time.time,
) -> Quote:
    """Periksa ketersediaan semua menu, lalu hitung total harga dari server (bukan dari klien)."""
    # Ambil daftar menu_id unik sambil mempertahankan urutan item.
    menu_ids = list(dict.fromkeys(item.menu_id for item in items))
    menus, used_cache = await _collect_menus(menu_ids, menu_client, snapshots, clock)

    # Kumpulkan menu yang tidak ditemukan (404) atau sedang habis (available=False).
    missing_ids = [menu_id for menu_id, menu in menus.items() if menu is None]
    if missing_ids:
        raise MenusNotFound(missing_ids)

    habis = [menu.name for menu in menus.values() if not menu.available]
    if habis:
        raise MenusNotAvailable(habis)

    lines: list[QuoteLine] = []
    total_amount = 0
    for item in items:
        menu = menus[item.menu_id]
        lines.append(
            QuoteLine(
                menu_id=item.menu_id,
                name=menu.name,
                quantity=item.quantity,
                unit_price=menu.price,
            )
        )
        total_amount += item.quantity * menu.price

    sumber_validasi = "cache" if used_cache else "live"
    return Quote(lines=lines, total_amount=total_amount, menu_validation=sumber_validasi)


async def _collect_menus(
    menu_ids: list[int],
    menu_client: MenuClient,
    snapshots: Snapshots,
    clock: Callable[[], float],
) -> tuple[dict[int, MenuItem | None], bool]:
    """Ambil data tiap menu dari menu-service; jika gagal, pakai snapshot maksimal 10 menit."""
    menus: dict[int, MenuItem | None] = {}
    pakai_cache = False

    for menu_id in menu_ids:
        if not pakai_cache:
            try:
                menu = await menu_client.get_menu(menu_id)
                if menu is None:
                    # Menu sudah tidak ada di menu-service, jadi hapus cadangan lamanya.
                    snapshots.delete(menu_id)
                else:
                    snapshots.save(menu, clock())
                menus[menu_id] = menu
                continue
            except MenuServiceUnavailable as err:
                logger.warning("menu-service sedang bermasalah (%s), beralih ke snapshot", err)
                # Jika satu menu sudah gagal, sisa menu pada pesanan ini langsung pakai snapshot.
                pakai_cache = True

        saved = snapshots.get(menu_id)
        if saved is None:
            raise NoMenuData(menu_id)

        menu_tersimpan, waktu_simpan = saved
        if clock() - waktu_simpan > SNAPSHOT_TTL_SECONDS:
            raise NoMenuData(menu_id)

        menus[menu_id] = menu_tersimpan

    return menus, pakai_cache
