"""MenuClient: timeout, retry, dan breaker. menu-service dipalsukan."""

import asyncio
import time

import httpx
import pytest
from fakes import FakeClock, FakeMenuService, make_menu_client

from app.clients.menu_client import MenuClient, MenuServiceUnavailable
from app.observability.context import use_correlation_id
from app.resilience.breaker import State


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def service():
    return FakeMenuService()


@pytest.fixture
def client(service, clock):
    return make_menu_client(service, clock)


def get(client, menu_id=1):
    return asyncio.run(client.get_menu(menu_id))


def test_success_forwards_correlation_id(client, service):
    async def scenario():
        with use_correlation_id("abc-123"):
            return await client.get_menu(1)

    assert asyncio.run(scenario()).price == 15000
    assert service.requests[0].headers["X-Correlation-ID"] == "abc-123"


def test_timeout_then_success_on_retry(client, service):
    service.failures = [httpx.ConnectTimeout("lambat")]
    assert get(client).name == "Ayam Goreng"
    assert len(service.requests) == 2
    assert client.breaker.state is State.CLOSED


def test_gateway_errors_are_retried_three_times(client, service):
    service.failures = [502, 503, 504]
    with pytest.raises(MenuServiceUnavailable):
        get(client)
    assert len(service.requests) == 3


def test_not_found_returns_none_without_retry(client, service):
    assert get(client, 99) is None
    assert len(service.requests) == 1


def test_http_500_is_unavailable_without_retry(client, service):
    service.failures = [500]
    with pytest.raises(MenuServiceUnavailable):
        get(client)
    assert len(service.requests) == 1


def test_unexpected_4xx_is_a_bug_and_does_not_open_breaker(client, service):
    service.failures = [401, 401, 401]
    for _ in range(3):
        with pytest.raises(httpx.HTTPStatusError):
            get(client)
    assert client.breaker.state is State.CLOSED


def test_body_outside_contract_is_unavailable():
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"id": 1}))
    client = MenuClient("http://menu-service", transport=transport)
    with pytest.raises(MenuServiceUnavailable):
        get(client)


def test_total_timeout_limits_each_attempt():
    attempts = []

    async def very_slow(request):
        attempts.append(1)
        await asyncio.sleep(5)
        return httpx.Response(200)

    client = MenuClient(
        "http://menu-service",
        total_timeout=0.05,
        backoff_base=0,
        transport=httpx.MockTransport(very_slow),
    )
    started = time.monotonic()
    with pytest.raises(MenuServiceUnavailable):
        get(client)
    assert len(attempts) == 3
    assert time.monotonic() - started < 1


def test_breaker_opens_after_three_failed_calls_and_skips_network(client, service):
    service.down = True
    for _ in range(3):
        with pytest.raises(MenuServiceUnavailable):
            get(client)
    assert client.breaker.state is State.OPEN
    assert len(service.requests) == 9  # 3 panggilan x 3 percobaan

    with pytest.raises(MenuServiceUnavailable):
        get(client)
    assert len(service.requests) == 9


def test_breaker_recovers_through_half_open_without_restart(client, service, clock):
    service.down = True
    for _ in range(3):
        with pytest.raises(MenuServiceUnavailable):
            get(client)

    service.down = False
    clock.now += 15
    assert client.breaker.state is State.HALF_OPEN
    assert get(client).price == 15000
    assert client.breaker.state is State.CLOSED
