import os
import tempfile

import pytest

# Database sementara untuk test. Harus disetel sebelum app.db diimpor.
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/menu-test.db"


@pytest.fixture
def client():
    # Diimpor di sini supaya test data murni tidak ikut memuat FastAPI.
    from fastapi.testclient import TestClient

    from app.main import app

    # Blok "with" menjalankan lifespan: tabel dibuat dan menu diisi.
    with TestClient(app) as test_client:
        yield test_client
