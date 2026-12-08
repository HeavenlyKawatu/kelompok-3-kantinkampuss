import os
import secrets
import tempfile
import time
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

# Semua nilai rahasia untuk test dibuat acak saat test berjalan, jadi tidak ada secret
# di repo. Env harus diisi sebelum app diimpor (db.py membaca DATABASE_URL saat import).
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/notification-test.db"
os.environ["JWT_SECRET"] = secrets.token_hex(32)
os.environ["RABBITMQ_DEFAULT_USER"] = secrets.token_hex(4)
os.environ["RABBITMQ_DEFAULT_PASS"] = secrets.token_hex(8)


@pytest.fixture(autouse=True)
def database():
    """Tabel siap dan kosong di awal setiap test."""
    from sqlalchemy import delete

    from app.db import Base, SessionLocal, engine
    from app.models import Notification

    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        db.execute(delete(Notification))
        db.commit()


@pytest.fixture
def client():
    from app.main import create_app

    # start_consumer=False: test API tidak boleh mencoba menghubungi broker.
    app = create_app(start_consumer=False)
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def make_event():
    """Payload order.created sesuai kontrak, dengan event_id dan correlation_id baru."""

    def _make(order_id=1, event_id=None):
        return {
            "event_id": event_id or str(uuid.uuid4()),
            "event_type": "order.created",
            "event_version": "1.0",
            "occurred_at": "2026-12-04T03:00:00Z",
            "correlation_id": str(uuid.uuid4()),
            "data": {
                "order_id": order_id,
                "user_id": 2,
                "username": "heavenly",
                "total_amount": 30000,
                "items": [
                    {
                        "menu_id": 1,
                        "name": "Ayam Goreng",
                        "quantity": 2,
                        "unit_price": 15000,
                    }
                ],
            },
        }

    return _make


@pytest.fixture
def make_token():
    from app.security import ALGORITHM, ISSUER

    def _make(role="admin", *, ttl=3600):
        now = int(time.time())
        claims = {
            "sub": "1",
            "username": role,
            "role": role,
            "iat": now,
            "exp": now + ttl,
            "iss": ISSUER,
        }
        return jwt.encode(claims, os.environ["JWT_SECRET"], algorithm=ALGORITHM)

    return _make


@pytest.fixture
def check_problem():
    """Periksa respons error berformat RFC 9457 dan kembalikan body-nya."""

    def _check(response, status, code):
        assert response.status_code == status, response.text
        assert response.headers["content-type"] == "application/problem+json"
        body = response.json()
        for field in (
            "type",
            "title",
            "status",
            "detail",
            "instance",
            "code",
            "correlation_id",
        ):
            assert body.get(field) not in (None, ""), f"field {field} kosong"
        assert body["status"] == status
        assert body["code"] == code
        kebab = code.lower().replace("_", "-")
        assert body["type"] == f"https://kantinkampus.example/problems/{kebab}"
        assert response.headers["x-correlation-id"] == body["correlation_id"]
        return body

    return _check
