"""Menjaga hal-hal yang sengaja diduplikasi antar service agar tidak menyimpang.

Test ini membaca folder service lain, jadi dijalankan dari checkout repo penuh (CI).
"""

import re
from pathlib import Path

from app.errors import PROBLEMS

REPO = Path(__file__).resolve().parents[3]
SERVICES = REPO / "services"


def read(service, filename):
    return (SERVICES / service / "app" / filename).read_text(encoding="utf-8")


def test_errors_py_is_identical_in_all_services():
    copies = {
        s: read(s, "errors.py")
        for s in ("menu-service", "order-service", "notification-service")
    }
    assert len(set(copies.values())) == 1, (
        "errors.py berbeda antar service; salin ulang dari satu sumber"
    )


def test_security_py_is_identical_where_tokens_are_verified():
    assert read("order-service", "security.py") == read(
        "notification-service", "security.py"
    )


def test_docs_list_exactly_the_registered_error_codes():
    text = (REPO / "docs" / "errors.md").read_text(encoding="utf-8")
    documented = set(
        re.findall(r"^\|\s*`([A-Z][A-Z_]*)`\s*\|", text, flags=re.MULTILINE)
    )
    assert documented == set(PROBLEMS), (
        f"hanya di errors.md: {sorted(documented - set(PROBLEMS))}; "
        f"hanya di kode: {sorted(set(PROBLEMS) - documented)}"
    )
