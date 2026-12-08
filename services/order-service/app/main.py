"""Titik masuk utama order-service (Service B) — Kantin Kampus UNSRAT.

Menjalankan secara lokal:
    uvicorn app.main:app --host 0.0.0.0 --port 8002
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.clients.menu_client import MenuClient
from app.config import Settings, load_settings
from app.db import Base, make_session_factory
from app.errors import install_error_handlers
from app.events.publisher import EventPublisher
from app.observability import setup_observability
from app.routers import auth, health, orders
from app.security import jwt_secret
from app.seed import seed_users
from app.snapshot_store import SnapshotStore


def create_app(
    settings: Settings | None = None,
    menu_client: MenuClient | None = None, 
    publisher=None, 
) -> FastAPI:
    """Rakit aplikasi FastAPI order-service lengkap dengan dependensinya."""
    pakai_pengaturan_khusus = settings is not None
    settings = settings or load_settings()
    sessions = make_session_factory(settings.database_url, create_tables=pakai_pengaturan_khusus)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        jwt_secret()
        Base.metadata.create_all(sessions.kw["bind"])
        with sessions() as db:
            seed_users(db)
        app.state.publisher.start()
        await app.state.publisher.wait_ready(timeout=3.0)
        yield
        await app.state.publisher.close()
        await app.state.menu_client.aclose()

    app = FastAPI(
        title="Kantin Kampus UNSRAT - order-service",
        version="1.0.0",
        lifespan=lifespan,
    )
    setup_observability(app, "order-service")

    menu_client = menu_client or MenuClient(settings.menu_service_url)
    publisher = publisher or EventPublisher(settings.rabbitmq_url)
    app.state.sessions = sessions
    app.state.snapshots = SnapshotStore(sessions)
    app.state.menu_client = menu_client
    app.state.publisher = publisher

    install_error_handlers(app)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(orders.router)
    return app


app = create_app()
