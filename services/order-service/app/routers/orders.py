"""Endpoint pesanan Kantin Kampus UNSRAT (buat, daftar, detail, dan ubah status)."""

import math
from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.errors import ApiError
from app.events.payload import build_order_created
from app.models import Order, OrderItem, utc_now
from app.observability.context import get_correlation_id
from app.ordering import (
    MenusNotAvailable,
    MenusNotFound,
    NoMenuData,
    OrderStatus,
    Quote,
    can_transition,
    quote_order,
)
from app.schemas import OrderCreate, OrderList, OrderOut, OrderStatusUpdate
from app.security import CurrentUser, require_role

router = APIRouter(prefix="/v1/orders", tags=["order-service"])

DbSession = Annotated[Session, Depends(get_session)]
Student = Annotated[CurrentUser, Depends(require_role("mahasiswa"))]
AnyUser = Annotated[CurrentUser, Depends(require_role("mahasiswa", "admin"))]


@router.post("", status_code=201, response_model=OrderOut)
async def create_order(
    body: OrderCreate, request: Request, response: Response, user: Student, session: DbSession
):
    """Buat pesanan baru setelah memvalidasi menu dan menghitung total dari server."""
    quote = await _quote_or_error(body, request)
    order = Order(
        user_id=user.id,
        username=user.username,
        status=OrderStatus.PENDING.value,
        total_amount=quote.total_amount,
        note=body.note,
        menu_validation=quote.menu_validation,
        items=[OrderItem(**asdict(line)) for line in quote.lines],
    )
    session.add(order)
    session.commit()

    # Terbitkan event SETELAH transaksi database commit. Jika RabbitMQ sedang mati,
    # pesanan tetap sah tersimpan dan kegagalan hanya dicatat di log.
    correlation_id = get_correlation_id() or ""
    event = build_order_created(order, correlation_id)
    await request.app.state.publisher.publish(event)

    response.headers["Location"] = f"/v1/orders/{order.id}"
    return order


async def _quote_or_error(body: OrderCreate, request: Request) -> Quote:
    """Jalankan pengecekan menu dan terjemahkan error bisnis menjadi Problem Details HTTP."""
    state = request.app.state
    try:
        return await quote_order(body.items, state.menu_client, state.snapshots)
    except MenusNotFound as err:
        rincian = [
            {"field": f"items.{index}.menu_id", "message": f"menu_id {item.menu_id} tidak ditemukan"}
            for index, item in enumerate(body.items)
            if item.menu_id in err.menu_ids
        ]
        raise ApiError("VALIDATION_ERROR", "Ada menu yang tidak ditemukan.", errors=rincian) from None
    except MenusNotAvailable as err:
        daftar_habis = ", ".join(err.names)
        raise ApiError("MENU_UNAVAILABLE", f"Menu sedang tidak tersedia: {daftar_habis}.") from None
    except NoMenuData:
        sisa_tunggu = math.ceil(state.menu_client.breaker.retry_after()) or 5
        raise ApiError(
            "MENU_SERVICE_UNAVAILABLE",
            "Layanan menu sedang bermasalah dan belum ada data cadangan. Coba lagi sebentar lagi.",
            headers={"Retry-After": str(sisa_tunggu)},
        ) from None


@router.get("", response_model=OrderList)
async def list_orders(user: AnyUser, session: DbSession):
    """Mahasiswa hanya melihat pesanannya sendiri; admin melihat semua pesanan."""
    query = select(Order).order_by(Order.id)
    if user.role != "admin":
        query = query.where(Order.user_id == user.id)
    orders = session.scalars(query).all()
    return {"data": orders, "total": len(orders)}


@router.get("/{order_id}", response_model=OrderOut)
async def get_order(order_id: int, user: AnyUser, session: DbSession):
    """Lihat detail satu pesanan (hanya pemilik pesanan atau admin)."""
    order = _find_order(session, order_id)
    if user.role != "admin" and order.user_id != user.id:
        raise ApiError("ORDER_ACCESS_DENIED", "Pesanan ini bukan milik Anda.")
    return order


@router.patch(
    "/{order_id}/status",
    response_model=OrderOut,
    dependencies=[Depends(require_role("admin"))],
)
async def update_status(order_id: int, body: OrderStatusUpdate, session: DbSession):
    """Ubah status pesanan sesuai alur (hanya untuk admin kantin)."""
    order = _find_order(session, order_id)
    status_sekarang = OrderStatus(order.status)
    if not can_transition(status_sekarang, body.status):
        pesan = f"Status {status_sekarang.value} tidak bisa diubah menjadi {body.status.value}."
        raise ApiError("INVALID_STATUS_TRANSITION", pesan)
    order.status = body.status.value
    order.updated_at = utc_now()
    session.commit()
    return order


def _find_order(session: Session, order_id: int) -> Order:
    """Cari pesanan berdasarkan id, atau lempar 404 ORDER_NOT_FOUND."""
    order = session.get(Order, order_id)
    if order is None:
        raise ApiError("ORDER_NOT_FOUND", f"Pesanan dengan id {order_id} tidak ditemukan.")
    return order
