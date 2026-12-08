"""Fungsi hashing dan verifikasi password menggunakan bcrypt."""

import secrets
from functools import cache

import bcrypt


def hash_password(password: str) -> str:
    """Ubah password teks menjadi hash bcrypt beserta salt acak."""
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    """Cocokkan password input dengan hash tersimpan; aman untuk input > 72 byte."""
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        # Sejak bcrypt 5.0, password melebihi 72 byte melempar ValueError.
        return False


@cache
def dummy_hash() -> str:
    """Hash tiruan agar waktu respons login untuk username yang tidak ada tetap setara.

    Dengan tetap menjalankan bcrypt pada username tak dikenal, pihak luar tidak bisa
    menebak daftar username yang terdaftar dari perbedaan waktu respons.
    """
    return hash_password(secrets.token_urlsafe(16))
