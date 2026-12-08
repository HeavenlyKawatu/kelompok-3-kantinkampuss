from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_returns_ok_with_service_name():
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "order-service"
    assert body["menu_breaker"] in {"CLOSED", "OPEN", "HALF_OPEN"}


def test_response_carries_generated_correlation_id():
    response = client.get("/health")

    assert response.headers["x-correlation-id"]


def test_incoming_correlation_id_is_echoed():
    response = client.get("/health", headers={"X-Correlation-ID": "abc-123"})

    assert response.headers["x-correlation-id"] == "abc-123"
