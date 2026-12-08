"""Aturan bisnis: total dari harga server, fallback snapshot, dan transisi status."""

import asyncio
import itertools

import pytest
from fakes import FakeClock, FakeMenuService, MemorySnapshots, make_menu_client

from app.ordering import (
    MenusNotAvailable,
    MenusNotFound,
    NoMenuData,
    OrderStatus,
    can_transition,
    quote_order,
)
from app.schemas import OrderItemIn


class Kitchen:
    def __init__(self):
        self.clock = FakeClock()
        self.menu = FakeMenuService()
        self.client = make_menu_client(self.menu, self.clock)
        self.snapshots = MemorySnapshots()

    def quote(self, *pairs):
        items = [OrderItemIn(menu_id=menu_id, quantity=qty) for menu_id, qty in pairs]
        return asyncio.run(quote_order(items, self.client, self.snapshots, self.clock))


@pytest.fixture
def kitchen():
    return Kitchen()


def test_live_quote_uses_price_from_menu_service(kitchen):
    quote = kitchen.quote((1, 2), (2, 1))
    assert quote.total_amount == 35000
    assert quote.menu_validation == "live"
    assert set(kitchen.snapshots.rows) == {1, 2}


def test_menu_service_down_uses_snapshot(kitchen):
    kitchen.quote((1, 1))
    kitchen.menu.down = True
    quote = kitchen.quote((1, 2))
    assert quote.menu_validation == "cache"
    assert quote.total_amount == 30000


def test_menu_service_down_without_snapshot(kitchen):
    kitchen.menu.down = True
    with pytest.raises(NoMenuData):
        kitchen.quote((1, 1))


def test_snapshot_expires_after_ten_minutes(kitchen):
    kitchen.quote((1, 1))
    kitchen.menu.down = True
    kitchen.clock.now += 600
    assert kitchen.quote((1, 1)).menu_validation == "cache"
    kitchen.clock.now += 1
    with pytest.raises(NoMenuData):
        kitchen.quote((1, 1))


def test_after_first_failure_other_items_skip_the_network(kitchen):
    kitchen.quote((1, 1), (2, 1))
    kitchen.menu.down = True
    kitchen.menu.requests.clear()
    kitchen.quote((1, 1), (2, 1))
    assert len(kitchen.menu.requests) == 3  # hanya menu pertama, 3 percobaan


def test_repeated_menu_is_looked_up_once(kitchen):
    assert kitchen.quote((1, 1), (1, 2)).total_amount == 45000
    assert len(kitchen.menu.requests) == 1


def test_deleted_menu_is_reported_and_snapshot_removed(kitchen):
    kitchen.quote((1, 1))
    del kitchen.menu.menus[1]
    with pytest.raises(MenusNotFound) as error:
        kitchen.quote((1, 1))
    assert error.value.menu_ids == [1]
    assert kitchen.snapshots.get(1) is None


def test_unavailable_menu_is_rejected(kitchen):
    with pytest.raises(MenusNotAvailable) as error:
        kitchen.quote((1, 1), (3, 1))
    assert error.value.names == ["Ayam Rica-Rica"]


VALID = [
    (OrderStatus.PENDING, OrderStatus.PREPARING),
    (OrderStatus.PREPARING, OrderStatus.READY),
    (OrderStatus.READY, OrderStatus.COMPLETED),
    (OrderStatus.PENDING, OrderStatus.CANCELLED),
    (OrderStatus.PREPARING, OrderStatus.CANCELLED),
]
INVALID = [pair for pair in itertools.product(OrderStatus, repeat=2) if pair not in VALID]


@pytest.mark.parametrize(("current", "new"), VALID)
def test_valid_transition(current, new):
    assert can_transition(current, new)


@pytest.mark.parametrize(("current", "new"), INVALID)
def test_invalid_transition(current, new):
    assert not can_transition(current, new)
