"""Test endpoint menu-service lewat HTTP (tanpa jaringan)."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.db import get_session, init_db
from app.main import app


def assert_problem(response, status, code):
    assert response.status_code == status
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert {"type", "title", "status", "detail", "instance"} <= body.keys()
    assert body["status"] == status
    assert body["code"] == code
    assert body["correlation_id"] == response.headers["x-correlation-id"]
    return body


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "menu-service"}


def test_list_menus(client):
    items = client.get("/v1/menus").json()["items"]
    assert [item["id"] for item in items] == list(range(1, 13))
    assert set(items[0]) == {"id", "name", "category", "price", "available"}


def test_get_menu(client):
    response = client.get("/v1/menus/1")
    assert response.status_code == 200
    assert response.json()["name"] == "Ayam Goreng"
    assert response.json()["price"] == 15000


def test_menu_not_found(client):
    body = assert_problem(client.get("/v1/menus/999"), 404, "MENU_NOT_FOUND")
    assert body["instance"] == "/v1/menus/999"


@pytest.mark.parametrize("bad_id", ["abc", "0", "99999999999999999999"])
def test_invalid_menu_id(client, bad_id):
    body = assert_problem(client.get(f"/v1/menus/{bad_id}"), 422, "VALIDATION_ERROR")
    assert body["errors"][0]["field"] == "path.id"


def test_unknown_route_uses_problem_details(client):
    assert_problem(client.get("/v1/tidak-ada"), 404, "NOT_FOUND")


def test_wrong_method_uses_problem_details(client):
    response = client.post("/v1/menus")
    assert_problem(response, 405, "METHOD_NOT_ALLOWED")
    assert "GET" in response.headers["allow"]


def test_correlation_id_is_returned(client):
    sent = str(uuid.uuid4())
    response = client.get("/health", headers={"X-Correlation-ID": sent})
    assert response.headers["x-correlation-id"] == sent


def test_internal_error_hides_details():
    def broken_session():
        raise RuntimeError("detail rahasia")

    app.dependency_overrides[get_session] = broken_session
    try:
        # False: biarkan aplikasi yang menjawab 500, jangan lempar ke test.
        with TestClient(app, raise_server_exceptions=False) as test_client:
            response = test_client.get("/v1/menus")
    finally:
        app.dependency_overrides.clear()
    assert_problem(response, 500, "INTERNAL_ERROR")
    assert "rahasia" not in response.text


def test_restart_does_not_duplicate_seed(client):
    init_db()  # dipanggil lagi, seperti saat service restart
    assert len(client.get("/v1/menus").json()["items"]) == 12
