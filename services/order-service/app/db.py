"""Koneksi database (SQLite)."""

import os

from fastapi import Request
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:////data/order.db")

# check_same_thread=False: FastAPI menjalankan endpoint sinkron di thread pool.
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def make_session_factory(database_url: str, *, create_tables: bool = True) -> sessionmaker[Session]:
    db_engine = create_engine(database_url, connect_args={"check_same_thread": False})
    if create_tables:
        Base.metadata.create_all(db_engine)  # tabel dibuat saat start, tanpa langkah manual
    return sessionmaker(db_engine, expire_on_commit=False)


async def get_session(request: Request):
    with request.app.state.sessions() as session:
        yield session


def get_db():
    with SessionLocal() as db:
        yield db
