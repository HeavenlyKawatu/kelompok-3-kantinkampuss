"""Titik masuk utama notification-service (Service C) — Kantin Kampus UNSRAT."""

import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from app.consumer import broker_params, run_consumer
from app.db import Base, engine
from app.errors import install_error_handlers
from app.observability import setup_observability
from app.routers import notifications
from app.security import jwt_secret


def create_app(start_consumer: bool = True) -> FastAPI:
    """Rakit aplikasi FastAPI notification-service beserta consumer RabbitMQ di latar belakang."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        jwt_secret()  # gagal cepat bila JWT_SECRET kosong atau kurang dari 32 karakter
        Base.metadata.create_all(engine)

        consumer_task = None
        if start_consumer:
            broker_params()  # pastikan kredensial RabbitMQ sudah diisi sebelum jalan
            # Consumer dijalankan sebagai background task, namun kita tunggu sebentar sampai
            # antrean & binding terdaftar di RabbitMQ sebelum /health menjawab siap.
            ready_event = asyncio.Event()
            consumer_task = asyncio.create_task(run_consumer(ready_event))
            with suppress(TimeoutError):
                await asyncio.wait_for(ready_event.wait(), timeout=3.0)

        yield

        if consumer_task:
            consumer_task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await consumer_task

    app = FastAPI(title="Kantin Kampus UNSRAT - notification-service", lifespan=lifespan)
    setup_observability(app, "notification-service")
    install_error_handlers(app)
    app.include_router(notifications.router)

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "notification-service"}

    return app


app = create_app()
