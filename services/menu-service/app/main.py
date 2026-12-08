"""Titik masuk utama menu-service (Service A) — Kantin Kampus UNSRAT."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.db import init_db
from app.errors import install_error_handlers
from app.observability import setup_observability
from app.routers import menus


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Kantin Kampus UNSRAT - menu-service",
    version="0.1.0",
    lifespan=lifespan,
)
setup_observability(app, "menu-service")
install_error_handlers(app)
app.include_router(menus.router)


@app.get("/health", tags=["menu-service"])
def health():
    return {"status": "ok", "service": "menu-service"}
