"""Pengaturan koneksi SQLite dan pengisian menu awal Kantin Kampus UNSRAT."""

import os

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.models import Base, Menu
from app.seed_data import MENUS

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./menu.db")

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(engine)


def init_db() -> None:
    """Buat tabel bila belum ada, lalu isi menu awal hanya jika tabel masih kosong."""
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        jumlah_menu = session.scalar(select(func.count()).select_from(Menu))
        if jumlah_menu == 0:
            for data_menu in MENUS:
                session.add(Menu(**data_menu))
            session.commit()


def get_session():
    """Buka satu sesi database untuk tiap request, lalu tutup otomatis setelah selesai."""
    with SessionLocal() as session:
        yield session
