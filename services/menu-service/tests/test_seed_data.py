"""Test data menu contoh; tidak butuh server atau database."""

from app.schemas import MenuList
from app.seed_data import MENUS


def test_seed_has_10_to_12_valid_menus():
    menus = MenuList(items=MENUS).items
    assert 10 <= len(menus) <= 12
    assert all(menu.price > 0 for menu in menus)


def test_seed_ids_and_names_are_unique():
    assert len({menu["id"] for menu in MENUS}) == len(MENUS)
    assert len({menu["name"] for menu in MENUS}) == len(MENUS)


def test_seed_matches_contract_examples():
    first = MENUS[0]
    assert (first["id"], first["name"], first["price"]) == (1, "Ayam Goreng", 15000)


def test_seed_has_unsrat_staples_and_drinks():
    names = {menu["name"] for menu in MENUS}
    assert {"Ayam Goreng", "Ayam Bakar", "Ikan Bakar"} <= names
    assert any(menu["category"] == "minuman" for menu in MENUS)


def test_seed_has_an_unavailable_menu():
    # Dibutuhkan untuk menguji 409 MENU_UNAVAILABLE di order-service.
    assert any(not menu["available"] for menu in MENUS)
