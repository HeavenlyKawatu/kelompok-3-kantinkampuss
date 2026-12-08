import secrets
import uuid

import pytest
from fastapi.testclient import TestClient

from app.errors import PROBLEMS, ApiError
from app.main import create_app


def app_with_route(path, func):
    app = create_app()
    app.add_api_route(path, func)
    return TestClient(app, raise_server_exceptions=False)


def test_unknown_route_is_problem_json(client, check_problem):
    r = client.get("/rute-tidak-ada")
    body = check_problem(r, 404, "NOT_FOUND")
    assert body["instance"] == "/rute-tidak-ada"


def test_method_not_allowed_is_problem_json(client, check_problem):
    r = client.get("/v1/auth/login")
    check_problem(r, 405, "METHOD_NOT_ALLOWED")
    assert "POST" in r.headers["allow"]


def test_validation_error_lists_each_field(client, check_problem):
    r = client.post("/v1/auth/login", json={})
    body = check_problem(r, 422, "VALIDATION_ERROR")
    assert {e["field"] for e in body["errors"]} == {"body.username", "body.password"}
    assert all(set(e) == {"field", "message", "type"} for e in body["errors"])


def test_malformed_json_is_problem_json(client, check_problem):
    r = client.post(
        "/v1/auth/login",
        content=b"{bukan json",
        headers={"Content-Type": "application/json"},
    )
    check_problem(r, 422, "VALIDATION_ERROR")


def test_unhandled_exception_is_500_without_leaking_details(check_problem):
    secret_detail = "detail-internal-" + secrets.token_hex(4)

    def boom():
        raise RuntimeError(secret_detail)

    with app_with_route("/boom", boom) as c:
        r = c.get("/boom")
    check_problem(r, 500, "INTERNAL_ERROR")
    assert secret_detail not in r.text
    assert "Traceback" not in r.text


@pytest.mark.parametrize("code", sorted(PROBLEMS))
def test_every_registered_code_renders_with_its_status(check_problem, code):
    def raiser():
        raise ApiError(code)

    with app_with_route("/raise", raiser) as c:
        r = c.get("/raise")
    check_problem(r, PROBLEMS[code][0], code)


def test_api_error_passes_through_detail_headers_and_errors(check_problem):
    extra = [{"field": "menu_id", "message": "tidak ada", "type": "contoh"}]

    def raiser():
        raise ApiError(
            "MENU_SERVICE_UNAVAILABLE",
            "Menu sedang tidak bisa dihubungi.",
            headers={"Retry-After": "5"},
            errors=extra,
        )

    with app_with_route("/raise", raiser) as c:
        r = c.get("/raise")
    body = check_problem(r, 503, "MENU_SERVICE_UNAVAILABLE")
    assert body["detail"] == "Menu sedang tidak bisa dihubungi."
    assert body["errors"] == extra
    assert r.headers["retry-after"] == "5"


def test_unknown_error_code_is_a_programming_error():
    with pytest.raises(ValueError):
        ApiError("KODE_TIDAK_ADA")


def test_correlation_id_from_header_is_echoed(client):
    r = client.get("/rute-tidak-ada", headers={"X-Correlation-ID": "abc-123"})
    assert r.json()["correlation_id"] == "abc-123"
    assert r.headers["x-correlation-id"] == "abc-123"


def test_unsafe_correlation_id_is_replaced_with_uuid(client):
    unsafe = "<script>alert(1)</script>"
    r = client.get("/rute-tidak-ada", headers={"X-Correlation-ID": unsafe})
    cid = r.json()["correlation_id"]
    assert cid != unsafe
    uuid.UUID(cid)  # UUID baru yang valid
