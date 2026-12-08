"""Satu test untuk tiap transisi circuit breaker."""

import asyncio

import pytest
from fakes import FakeClock

from app.resilience.breaker import CircuitBreaker, CircuitOpenError, State


class Boom(Exception):
    pass


async def succeed():
    return "ok"


async def fail():
    raise Boom


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def breaker(clock):
    return CircuitBreaker((Boom,), failure_threshold=3, reset_timeout=15, clock=clock)


def call(breaker, operation):
    return asyncio.run(breaker.call(operation))


def fail_times(breaker, times):
    for _ in range(times):
        with pytest.raises(Boom):
            call(breaker, fail)


def test_closed_passes_result_through(breaker):
    assert call(breaker, succeed) == "ok"
    assert breaker.state is State.CLOSED


def test_stays_closed_below_threshold(breaker):
    fail_times(breaker, 2)
    assert breaker.state is State.CLOSED


def test_third_consecutive_failure_opens(breaker):
    fail_times(breaker, 3)
    assert breaker.state is State.OPEN
    assert breaker.retry_after() == 15


def test_success_resets_failure_count(breaker):
    fail_times(breaker, 2)
    call(breaker, succeed)
    fail_times(breaker, 2)
    assert breaker.state is State.CLOSED


def test_open_rejects_without_calling(breaker):
    fail_times(breaker, 3)
    calls = []

    async def spy():
        calls.append(1)

    with pytest.raises(CircuitOpenError):
        call(breaker, spy)
    assert calls == []


def test_open_becomes_half_open_after_reset_timeout(breaker, clock):
    fail_times(breaker, 3)
    clock.now += 14
    assert breaker.state is State.OPEN
    clock.now += 1
    assert breaker.state is State.HALF_OPEN


def test_half_open_success_closes(breaker, clock):
    fail_times(breaker, 3)
    clock.now += 15
    assert call(breaker, succeed) == "ok"
    assert breaker.state is State.CLOSED


def test_half_open_failure_opens_again(breaker, clock):
    fail_times(breaker, 3)
    clock.now += 15
    fail_times(breaker, 1)
    assert breaker.state is State.OPEN
    assert breaker.retry_after() == 15


def test_half_open_allows_only_one_probe(breaker, clock):
    fail_times(breaker, 3)
    clock.now += 15

    async def scenario():
        release = asyncio.Event()

        async def slow():
            await release.wait()
            return "ok"

        probe = asyncio.create_task(breaker.call(slow))
        await asyncio.sleep(0)  # beri kesempatan percobaan pertama mulai
        with pytest.raises(CircuitOpenError):
            await breaker.call(succeed)
        release.set()
        assert await probe == "ok"

    asyncio.run(scenario())
    assert breaker.state is State.CLOSED


def test_unrelated_error_is_not_counted_and_frees_probe(breaker, clock):
    async def bug():
        raise KeyError("bug")

    fail_times(breaker, 3)
    clock.now += 15
    with pytest.raises(KeyError):
        call(breaker, bug)
    assert breaker.state is State.HALF_OPEN
    assert call(breaker, succeed) == "ok"
