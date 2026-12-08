"""Test API order-service: SQLite di folder sementara, menu-service dan broker palsu."""

import pytest
from fakes import FakeClock, FakeMenuService, FakePublisher, make_menu_client
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.security import CurrentUser, get_current_user

ADMIN = CurrentUser(1, "admin", "admin")
STUDENT = CurrentUser(2, "heavenly", "mahasiswa")
OTHER_STUDENT = CurrentUser(3, "risha", "mahasiswa")


class Api:
    def __init__(self, folder):
        self.clock = FakeClock()
        self.menu = FakeMenuService()
        self.publisher = FakePublisher()
        self.user = STUDENT
        settings = Settings(f"sqlite:///{folder}/test.db", "http://menu-service", "amqp://x")
        app = create_app(settings, make_menu_client(self.menu, self.clock), self.publisher)
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.http = TestClient(app)  # tanpa "with": lifespan (koneksi broker) tidak dijalankan

    def order(self, *pairs, headers=None):
        items = [{"menu_id": menu_id, "quantity": qty} for menu_id, qty in pairs]
        return self.http.post("/v1/orders", json={"items": items}, headers=headers)

    def set_status(self, order_id, status):
        self.user = ADMIN
        return self.http.patch(f"/v1/orders/{order_id}/status", json={"status": status})


@pytest.fixture
def api(tmp_path):
    return Api(tmp_path)


def assert_problem(response, status, code):
    assert response.status_code == status
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == code


def test_create_order(api):
    response = api.order((1, 2), (2, 1))
    assert response.status_code == 201
    body = response.json()
    assert response.headers["Location"] == f"/v1/orders/{body['id']}"
    assert body["total_amount"] == 35000
    assert body["status"] == "PENDING"
    assert body["menu_validation"] == "live"
    assert api.http.get(response.headers["Location"]).json()["items"] == body["items"]


def test_event_published_exactly_once_with_correlation_id(api):
    response = api.order((1, 1), headers={"X-Correlation-ID": "demo-1"})
    [event] = api.publisher.events
    assert event["data"]["order_id"] == response.json()["id"]
    assert event["correlation_id"] == "demo-1"
    assert response.headers["X-Correlation-ID"] == "demo-1"
    assert api.menu.requests[0].headers["X-Correlation-ID"] == "demo-1"


def test_order_is_kept_when_publish_fails(api):
    api.publisher.succeed = False
    assert api.order((1, 1)).status_code == 201
    assert api.http.get("/v1/orders").json()["total"] == 1


def test_client_cannot_send_its_own_price(api):
    item = {"menu_id": 1, "quantity": 1, "unit_price": 1}
    response = api.http.post("/v1/orders", json={"items": [item]})
    assert_problem(response, 422, "VALIDATION_ERROR")


@pytest.mark.parametrize("quantity", [0, 21])
def test_quantity_out_of_range(api, quantity):
    assert_problem(api.order((1, quantity)), 422, "VALIDATION_ERROR")


def test_unknown_menu(api):
    response = api.order((1, 1), (99, 1))
    assert_problem(response, 422, "VALIDATION_ERROR")
    assert response.json()["errors"][0]["field"] == "items.1.menu_id"
    assert api.publisher.events == []


def test_unavailable_menu(api):
    assert_problem(api.order((3, 1)), 409, "MENU_UNAVAILABLE")
    assert api.publisher.events == []


def test_menu_down_with_snapshot(api):
    api.order((1, 1))
    api.menu.down = True
    response = api.order((1, 1))
    assert response.status_code == 201
    assert response.json()["menu_validation"] == "cache"


def test_menu_down_without_snapshot_keeps_other_endpoints_working(api):
    api.menu.down = True
    response = api.order((1, 1))
    assert_problem(response, 503, "MENU_SERVICE_UNAVAILABLE")
    assert int(response.headers["Retry-After"]) > 0
    assert api.http.get("/v1/orders").status_code == 200
    assert api.http.get("/health").status_code == 200


def test_breaker_is_shown_in_health_and_recovers(api):
    api.order((1, 1))
    api.menu.down = True
    for _ in range(3):
        assert api.order((1, 1)).status_code == 201
    assert api.http.get("/health").json()["menu_breaker"] == "OPEN"

    api.menu.down = False
    api.clock.now += 15
    assert api.order((1, 1)).json()["menu_validation"] == "live"
    assert api.http.get("/health").json()["menu_breaker"] == "CLOSED"


def test_status_flow(api):
    order_id = api.order((1, 1)).json()["id"]
    for status in ("PREPARING", "READY", "COMPLETED"):
        assert api.set_status(order_id, status).json()["status"] == status
    assert_problem(api.set_status(order_id, "CANCELLED"), 409, "INVALID_STATUS_TRANSITION")


def test_status_cannot_skip_steps(api):
    order_id = api.order((1, 1)).json()["id"]
    assert_problem(api.set_status(order_id, "COMPLETED"), 409, "INVALID_STATUS_TRANSITION")


def test_students_only_see_their_own_orders(api):
    first = api.order((1, 1)).json()["id"]
    api.user = OTHER_STUDENT
    api.order((2, 1))
    assert api.http.get("/v1/orders").json()["total"] == 1
    assert_problem(api.http.get(f"/v1/orders/{first}"), 403, "ORDER_ACCESS_DENIED")
    assert_problem(api.http.get("/v1/orders/999"), 404, "ORDER_NOT_FOUND")
    api.user = ADMIN
    assert api.http.get("/v1/orders").json()["total"] == 2
