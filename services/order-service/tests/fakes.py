"""Objek tiruan (fake) menu-service, jam, snapshot, dan broker untuk test tanpa Docker."""

import httpx

from app.clients.menu_client import MenuClient, MenuItem, MenuServiceUnavailable
from app.resilience.breaker import CircuitBreaker


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def menu(menu_id: int, name: str, price: int, available: bool = True) -> dict:
    return {
        "id": menu_id,
        "name": name,
        "category": "makanan",
        "price": price,
        "available": available,
    }


class FakeMenuService:
    """Tiruan menu-service Kantin Kampus UNSRAT untuk httpx.MockTransport."""

    def __init__(self) -> None:
        self.menus = {
            1: menu(1, "Ayam Goreng", 15000),
            2: menu(2, "Es Teh Manis", 5000),
            3: menu(3, "Ayam Rica-Rica", 16000, available=False),
        }
        self.down = False
        self.failures: list[int | Exception] = []  # daftar error berurutan untuk simulasi retry
        self.requests: list[httpx.Request] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.failures:
            failure = self.failures.pop(0)
            if isinstance(failure, int):
                return httpx.Response(failure)
            raise failure
        if self.down:
            raise httpx.ConnectError("menu-service mati", request=request)
        found = self.menus.get(int(request.url.path.rsplit("/", 1)[-1]))
        if found is None:
            return httpx.Response(404, json={"code": "MENU_NOT_FOUND"})
        return httpx.Response(200, json=found)


def make_menu_client(service: FakeMenuService, clock: FakeClock) -> MenuClient:
    breaker = CircuitBreaker((MenuServiceUnavailable,), clock=clock)
    return MenuClient(
        "http://menu-service",
        breaker,
        backoff_base=0,  # test tidak perlu menunggu jeda backoff asli
        transport=httpx.MockTransport(service.handle),
    )


class MemorySnapshots:
    def __init__(self) -> None:
        self.rows: dict[int, tuple[MenuItem, float]] = {}

    def save(self, menu: MenuItem, fetched_at: float) -> None:
        self.rows[menu.id] = (menu, fetched_at)

    def get(self, menu_id: int) -> tuple[MenuItem, float] | None:
        return self.rows.get(menu_id)

    def delete(self, menu_id: int) -> None:
        self.rows.pop(menu_id, None)


class FakePublisher:
    def __init__(self) -> None:
        self.events: list[dict] = []
        self.succeed = True

    async def publish(self, event: dict) -> bool:
        self.events.append(event)
        return self.succeed
