"""Test login, hashing bcrypt, dan akun mahasiswa UNSRAT (Heavenly Kawatu, Risha Chyntia, Stacy)."""

import os
import secrets

import jwt
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db import Base, SessionLocal
from app.models import User
from app.passwords import dummy_hash
from app.routers import auth
from app.security import ISSUER
from app.seed import seed_users


def login(client, username, password):
    return client.post(
        "/v1/auth/login", json={"username": username, "password": password}
    )


def without_cid(body):
    return {key: value for key, value in body.items() if key != "correlation_id"}


@pytest.mark.parametrize("username", ["heavenly", "risha", "stacy"])
def test_login_success_returns_token_with_expected_claims(client, username):
    r = login(client, username, os.environ["SEED_STUDENT_PASSWORD"])
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 3600
    claims = jwt.decode(
        body["access_token"],
        os.environ["JWT_SECRET"],
        algorithms=["HS256"],
        issuer=ISSUER,
    )
    assert claims["username"] == username
    assert claims["role"] == "mahasiswa"
    assert set(claims) == {"sub", "username", "role", "iat", "exp", "iss"}
    assert claims["exp"] - claims["iat"] == 3600


def test_wrong_password_is_401(client, check_problem):
    r = login(client, "heavenly", secrets.token_urlsafe(8))
    check_problem(r, 401, "AUTH_INVALID_CREDENTIALS")


def test_unknown_user_and_wrong_password_are_indistinguishable(client, check_problem):
    wrong_password = login(client, "heavenly", secrets.token_urlsafe(8))
    unknown_user = login(client, "tidak-ada", secrets.token_urlsafe(8))
    check_problem(wrong_password, 401, "AUTH_INVALID_CREDENTIALS")
    check_problem(unknown_user, 401, "AUTH_INVALID_CREDENTIALS")
    # Isi error harus sama persis (kecuali correlation_id yang unik per permintaan).
    assert without_cid(wrong_password.json()) == without_cid(unknown_user.json())


def test_unknown_user_still_runs_bcrypt(client, monkeypatch):
    compared_hashes = []
    real_verify = auth.verify_password

    def spy(password, password_hash):
        compared_hashes.append(password_hash)
        return real_verify(password, password_hash)

    monkeypatch.setattr(auth, "verify_password", spy)
    login(client, "tidak-ada", secrets.token_urlsafe(8))
    assert compared_hashes == [dummy_hash()]


def test_login_validation_error_does_not_echo_input(client, check_problem):
    too_long = "A" + secrets.token_urlsafe(150)  # lebih dari 128 karakter
    r = login(client, "heavenly", too_long)
    body = check_problem(r, 422, "VALIDATION_ERROR")
    assert body["errors"][0]["field"] == "body.password"
    assert too_long not in r.text


def test_passwords_are_stored_as_bcrypt_hashes(client):
    with SessionLocal() as db:
        users = {u.username: u for u in db.scalars(select(User))}
    assert set(users) >= {"admin", "heavenly", "risha", "stacy"}
    assert users["heavenly"].full_name == "Heavenly Kawatu"
    assert users["risha"].full_name == "Risha Chyntia"
    assert users["stacy"].full_name == "Stacy"
    plain = {os.environ["SEED_ADMIN_PASSWORD"], os.environ["SEED_STUDENT_PASSWORD"]}
    for user in users.values():
        assert user.password_hash.startswith("$2")
        assert user.password_hash not in plain


def test_seed_is_idempotent(client):
    with SessionLocal() as db:
        seed_users(db)
        seed_users(db)
        assert len(db.scalars(select(User)).all()) == 4


def test_seed_without_password_env_fails_fast(monkeypatch, tmp_path):
    monkeypatch.delenv("SEED_ADMIN_PASSWORD")
    engine = create_engine(f"sqlite:///{tmp_path}/kosong.db")
    Base.metadata.create_all(engine)
    with (
        Session(engine) as db,
        pytest.raises(RuntimeError, match="SEED_ADMIN_PASSWORD"),
    ):
        seed_users(db)


def test_token_from_login_is_accepted_by_guards(client, check_problem):
    student = login(client, "heavenly", os.environ["SEED_STUDENT_PASSWORD"]).json()
    admin = login(client, "admin", os.environ["SEED_ADMIN_PASSWORD"]).json()
    as_student = {"Authorization": f"Bearer {student['access_token']}"}
    as_admin = {"Authorization": f"Bearer {admin['access_token']}"}

    check_problem(
        client.patch("/v1/orders/1/status", headers=as_student),
        403,
        "AUTH_FORBIDDEN_ROLE",
    )
    check_problem(
        client.post("/v1/orders", headers=as_admin), 403, "AUTH_FORBIDDEN_ROLE"
    )
    assert client.get("/v1/orders", headers=as_student).status_code not in (401, 403)
    assert client.get("/v1/orders", headers=as_admin).status_code not in (401, 403)
