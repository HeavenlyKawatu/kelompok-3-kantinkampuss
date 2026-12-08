"""Test kontrak: pasangan method+path di docs/api/openapi.yaml harus sama dengan yang diekspos aplikasi.

Dua tingkat, supaya CI tidak merah selama fitur masih dikerjakan:
- selalu: tidak boleh ada endpoint di aplikasi yang belum tercatat di kontrak;
- CONTRACT_STRICT=1 (aktifkan saat fitur selesai): kontrak juga tidak boleh memuat endpoint
  yang belum diimplementasikan, dan berkas openapi.yaml wajib ada.
Operasi milik service ini dikenali dari tag di openapi.yaml yang sama dengan nama folder service.
"""

import os
import re
from pathlib import Path

import pytest
import yaml

from app.main import app

SERVICE_DIR = Path(__file__).resolve().parents[1]
SERVICE_TAG = SERVICE_DIR.name
OPENAPI_FILE = SERVICE_DIR.parents[1] / "docs" / "api" / "openapi.yaml"
STRICT = os.getenv("CONTRACT_STRICT") == "1"
HTTP_METHODS = {"get", "post", "put", "patch", "delete"}


def normalize(path: str) -> str:
    """/v1/menus/{id} dan /v1/menus/{menu_id} dianggap sama."""
    return re.sub(r"\{[^}]+\}", "{}", path)


def operations(spec: dict, tag: str | None = None) -> set[tuple[str, str]]:
    """Himpunan (METHOD, path) dari spesifikasi OpenAPI; dibatasi ke satu tag bila diberikan."""
    found = set()
    for path, item in (spec.get("paths") or {}).items():
        for method, operation in item.items():
            if method in HTTP_METHODS and (tag is None or tag in operation.get("tags", [])):
                found.add((method.upper(), normalize(path)))
    return found


@pytest.fixture(scope="module")
def documented() -> set[tuple[str, str]]:
    if not OPENAPI_FILE.exists():
        message = f"{OPENAPI_FILE} belum ada (disiapkan Anggota 1)"
        if STRICT:
            pytest.fail(message)
        pytest.skip(message)
    spec = yaml.safe_load(OPENAPI_FILE.read_text(encoding="utf-8"))
    return operations(spec, tag=SERVICE_TAG)


def test_every_implemented_endpoint_is_in_the_contract(documented):
    implemented = operations(app.openapi())

    assert documented, f"Tidak ada operasi bertag '{SERVICE_TAG}' di openapi.yaml; samakan nama tag"
    assert implemented - documented == set(), "Endpoint ada di aplikasi tetapi belum ada di kontrak"


def test_every_contract_endpoint_is_implemented(documented):
    if not STRICT:
        pytest.skip("Aktifkan CONTRACT_STRICT=1 saat semua fitur sudah selesai")

    assert documented - operations(app.openapi()) == set(), "Endpoint ada di kontrak tetapi belum diimplementasikan"
