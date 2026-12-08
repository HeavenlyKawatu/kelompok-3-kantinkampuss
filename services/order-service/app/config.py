"""Konfigurasi order-service dari environment variable (tanpa secret di kode)."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    menu_service_url: str
    rabbitmq_url: str


def _build_rabbitmq_url() -> str:
    """Ambil RABBITMQ_URL langsung, atau susun dari komponen host/user/password di Compose."""
    url = os.getenv("RABBITMQ_URL")
    if url:
        return url

    user = os.getenv("RABBITMQ_USER") or os.getenv("RABBITMQ_DEFAULT_USER")
    password = os.getenv("RABBITMQ_PASS") or os.getenv("RABBITMQ_DEFAULT_PASS")
    if user and password:
        host = os.getenv("RABBITMQ_HOST", "rabbitmq")
        port = os.getenv("RABBITMQ_PORT", "5672")
        return f"amqp://{user}:{password}@{host}:{port}/"
    return ""


def load_settings() -> Settings:
    """Muat pengaturan saat aplikasi dijalankan."""
    return Settings(
        database_url=os.getenv("DATABASE_URL", "sqlite:////data/order.db"),
        menu_service_url=os.getenv("MENU_SERVICE_URL", "http://menu-service:8000"),
        rabbitmq_url=_build_rabbitmq_url(),
    )
