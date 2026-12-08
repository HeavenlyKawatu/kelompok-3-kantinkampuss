"""Endpoint pemeriksaan kesehatan order-service."""

from fastapi import APIRouter, Request

router = APIRouter(tags=["order-service"])


@router.get("/health")
async def health(request: Request):
    """Laporkan kondisi order-service beserta status circuit breaker ke menu-service.

    Sengaja tidak memanggil menu-service agar order-service tetap dinilai sehat
    meski menu-service sedang mati.
    """
    return {
        "status": "ok",
        "service": "order-service",
        "menu_breaker": request.app.state.menu_client.breaker.state,
    }
