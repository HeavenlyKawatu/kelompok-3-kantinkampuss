"""Endpoint untuk melihat daftar dan detail menu Kantin Kampus UNSRAT."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.errors import ApiError
from app.models import Menu
from app.schemas import MenuList, MenuOut

# Tag disamakan dengan nama folder service agar sesuai dengan test kontrak OpenAPI.
router = APIRouter(tags=["menu-service"])

SessionDep = Annotated[Session, Depends(get_session)]
# Batasi nilai id sesuai integer 32-bit agar angka terlalu besar ditolak 422, bukan error database.
MenuId = Annotated[int, Path(ge=1, le=2_147_483_647)]


@router.get("/v1/menus", response_model=MenuList)
def list_menus(session: SessionDep):
    """Tampilkan seluruh menu di kantin, diurutkan dari id terkecil."""
    daftar_menu = session.scalars(select(Menu).order_by(Menu.id)).all()
    return {"items": daftar_menu}


@router.get("/v1/menus/{id}", response_model=MenuOut)
def get_menu(id: MenuId, session: SessionDep):
    """Ambil detail satu menu berdasarkan id."""
    menu = session.get(Menu, id)
    if menu is None:
        raise ApiError("MENU_NOT_FOUND", f"Menu dengan id {id} tidak ditemukan di Kantin Kampus UNSRAT.")
    return menu
