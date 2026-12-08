import base64
import json
import secrets
import time

import pytest

from app.security import ISSUER, jwt_secret

ORDER_ENDPOINTS = [
    ("POST", "/v1/orders"),
    ("GET", "/v1/orders"),
    ("GET", "/v1/orders/1"),
    ("PATCH", "/v1/orders/1/status"),
]


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def b64(data):
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


def tamper_role(token, new_role):
    """Ganti peran di payload tanpa menandatangani ulang (serangan eskalasi hak akses)."""
    header, payload, signature = token.split(".")
    padded = payload + "=" * (-len(payload) % 4)
    claims = json.loads(base64.urlsafe_b64decode(padded))
    claims["role"] = new_role
    return f"{header}.{b64(claims)}.{signature}"


def alg_none_token():
    now = int(time.time())
    claims = {
        "sub": "1",
        "username": "admin",
        "role": "admin",
        "iat": now,
        "exp": now + 3600,
        "iss": ISSUER,
    }
    return f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64(claims)}."


@pytest.mark.parametrize(("method", "path"), ORDER_ENDPOINTS)
def test_no_token_is_401(client, check_problem, method, path):
    r = client.request(method, path)
    check_problem(r, 401, "AUTH_TOKEN_MISSING")
    assert r.headers["www-authenticate"] == "Bearer"


def test_non_bearer_scheme_counts_as_missing_token(client, check_problem):
    r = client.get("/v1/orders", headers={"Authorization": "Basic dXNlcjpwYXNz"})
    check_problem(r, 401, "AUTH_TOKEN_MISSING")


def test_expired_token_is_401(client, make_token, check_problem):
    r = client.get("/v1/orders", headers=bearer(make_token(ttl=-10)))
    check_problem(r, 401, "AUTH_TOKEN_EXPIRED")


def test_tampered_token_is_401(client, make_token, check_problem):
    forged = tamper_role(make_token("mahasiswa"), "admin")
    r = client.patch("/v1/orders/1/status", headers=bearer(forged))
    check_problem(r, 401, "AUTH_TOKEN_INVALID")


@pytest.mark.parametrize(
    "kind",
    [
        "garbage",
        "wrong_secret",
        "wrong_issuer",
        "missing_exp",
        "unknown_role",
        "alg_none",
    ],
)
def test_other_invalid_tokens_are_401(client, make_token, check_problem, kind):
    token = {
        "garbage": lambda: "bukan.token.jwt",
        "wrong_secret": lambda: make_token(secret=secrets.token_hex(32)),
        "wrong_issuer": lambda: make_token(issuer="penerbit-lain"),
        "missing_exp": lambda: make_token(drop=("exp",)),
        "unknown_role": lambda: make_token("superuser"),
        "alg_none": alg_none_token,
    }[kind]()
    r = client.get("/v1/orders", headers=bearer(token))
    check_problem(r, 401, "AUTH_TOKEN_INVALID")


def test_student_cannot_update_order_status(client, make_token, check_problem):
    r = client.patch("/v1/orders/1/status", headers=bearer(make_token("mahasiswa")))
    check_problem(r, 403, "AUTH_FORBIDDEN_ROLE")


def test_admin_cannot_create_order(client, make_token, check_problem):
    r = client.post("/v1/orders", headers=bearer(make_token("admin")))
    check_problem(r, 403, "AUTH_FORBIDDEN_ROLE")


def test_allowed_roles_pass_the_guard(client, make_token):
    # Lolos guard berarti bukan 401/403. Isi respons mengikuti implementasi Anggota 2.
    allowed = [
        ("POST", "/v1/orders", "mahasiswa"),
        ("GET", "/v1/orders", "mahasiswa"),
        ("GET", "/v1/orders", "admin"),
        ("GET", "/v1/orders/1", "mahasiswa"),
        ("GET", "/v1/orders/1", "admin"),
        ("PATCH", "/v1/orders/1/status", "admin"),
    ]
    for method, path, role in allowed:
        r = client.request(method, path, headers=bearer(make_token(role)))
        assert r.status_code not in (401, 403), (method, path, role)


def test_auth_runs_before_validation(client):
    # Token tidak ada + path tidak valid: harus 401, bukan 422 (tidak bocor info struktur).
    assert client.get("/v1/orders/bukan-angka").status_code == 401


def test_short_jwt_secret_is_rejected(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "pendek")
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        jwt_secret()
