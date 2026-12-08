"""Pengisian akun awal Kantin Kampus UNSRAT saat aplikasi pertama kali menyala."""

import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.passwords import hash_password

# Daftar akun uji: (username, nama_lengkap, peran, nama_env_password).
# Password selalu diambil dari .env, tidak pernah ditulis langsung di kode.
SEED_ACCOUNTS = (
    ("admin", "Admin Kantin UNSRAT", "admin", "SEED_ADMIN_PASSWORD"),
    ("heavenly", "Heavenly Kawatu", "mahasiswa", "SEED_STUDENT_PASSWORD"),
    ("risha", "Risha Chyntia", "mahasiswa", "SEED_STUDENT_PASSWORD"),
    ("stacy", "Stacy", "mahasiswa", "SEED_STUDENT_PASSWORD"),
)


def seed_users(db: Session) -> None:
    """Buat akun admin dan mahasiswa UNSRAT jika belum ada di database."""
    for username, full_name, role, env_name in SEED_ACCOUNTS:
        sudah_ada = db.scalar(select(User).where(User.username == username))
        if sudah_ada:
            continue

        password = os.environ.get(env_name)
        if not password:
            raise RuntimeError(
                f"Variabel environment {env_name} wajib diisi untuk membuat akun '{username}'."
            )

        db.add(
            User(
                username=username,
                full_name=full_name,
                role=role,
                password_hash=hash_password(password),
            )
        )
    db.commit()
