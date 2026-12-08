import pytest
from fastapi.testclient import TestClient

from app.consumer import OrderCreatedEvent, save_notification
from app.main import create_app


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_health_is_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "notification-service"}


def test_notifications_require_a_token(client, check_problem):
    check_problem(client.get("/v1/notifications"), 401, "AUTH_TOKEN_MISSING")


def test_students_cannot_read_notifications(client, make_token, check_problem):
    r = client.get("/v1/notifications", headers=bearer(make_token("mahasiswa")))
    check_problem(r, 403, "AUTH_FORBIDDEN_ROLE")


def test_expired_token_is_rejected(client, make_token, check_problem):
    r = client.get("/v1/notifications", headers=bearer(make_token("admin", ttl=-10)))
    check_problem(r, 401, "AUTH_TOKEN_EXPIRED")


def test_admin_lists_and_filters_by_order_id(client, make_token, make_event):
    for order_id in (1, 2):
        save_notification(
            OrderCreatedEvent.model_validate(make_event(order_id=order_id))
        )
    admin = bearer(make_token("admin"))

    everything = client.get("/v1/notifications", headers=admin).json()
    assert [row["order_id"] for row in everything] == [1, 2]

    only_two = client.get(
        "/v1/notifications", params={"order_id": 2}, headers=admin
    ).json()
    assert [row["order_id"] for row in only_two] == [2]
    assert set(only_two[0]) == {
        "id",
        "event_id",
        "order_id",
        "user_id",
        "username",
        "message",
        "correlation_id",
        "created_at",
    }


def test_invalid_order_id_is_422_but_only_after_auth(client, make_token, check_problem):
    assert (
        client.get("/v1/notifications", params={"order_id": "abc"}).status_code == 401
    )
    r = client.get(
        "/v1/notifications",
        params={"order_id": "abc"},
        headers=bearer(make_token("admin")),
    )
    body = check_problem(r, 422, "VALIDATION_ERROR")
    assert body["errors"][0]["field"] == "query.order_id"


def test_unknown_route_is_problem_json(client, check_problem):
    check_problem(client.get("/rute-tidak-ada"), 404, "NOT_FOUND")


def test_wrong_method_is_problem_json(client, check_problem):
    r = client.post("/health")
    check_problem(r, 405, "METHOD_NOT_ALLOWED")
    assert "GET" in r.headers["allow"]


def test_unhandled_exception_is_500_problem_json(check_problem):
    app = create_app(start_consumer=False)

    def boom():
        raise RuntimeError("detail-internal")

    app.add_api_route("/boom", boom)
    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.get("/boom")
    check_problem(r, 500, "INTERNAL_ERROR")
    assert "detail-internal" not in r.text


def test_service_refuses_to_start_with_a_weak_jwt_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "pendek")
    with (
        pytest.raises(RuntimeError, match="JWT_SECRET"),
        TestClient(create_app(start_consumer=False)),
    ):
        pass


def test_service_refuses_to_start_without_broker_credentials(monkeypatch):
    monkeypatch.delenv("RABBITMQ_DEFAULT_PASS")
    with (
        pytest.raises(RuntimeError, match="RABBITMQ_DEFAULT_PASS"),
        TestClient(create_app()),
    ):
        pass
