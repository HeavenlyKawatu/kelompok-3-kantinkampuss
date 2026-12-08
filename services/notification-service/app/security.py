"""Verifikasi JWT dan pembatasan peran (require_role).

SALINAN IDENTIK di order-service dan notification-service (tanpa paket bersama);
tests/test_consistency.py di order-service gagal bila salinannya berbeda.
Token hanya DITERBITKAN oleh order-service (app/routers/auth.py). Modul ini
hanya memverifikasi, dengan JWT_SECRET yang sama dari environment.
"""

import os
from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.errors import ApiError

ALGORITHM = "HS256"
ISSUER = os.getenv("JWT_ISSUER", "kantinkampus")
ROLES = ("mahasiswa", "admin")

# auto_error=False: error dilempar sendiri (ApiError) supaya formatnya Problem Details.
_bearer = HTTPBearer(auto_error=False)
_CHALLENGE = {"WWW-Authenticate": "Bearer"}


@dataclass(frozen=True)
class CurrentUser:
    id: int
    username: str
    role: str


def jwt_secret() -> str:
    """Secret HS256 dari env. Dipanggil saat start agar salah konfigurasi cepat ketahuan."""
    secret = os.environ.get("JWT_SECRET", "")
    if len(secret) < 32:  # HS256 butuh kunci minimal 256 bit (RFC 7518 bagian 3.2)
        raise RuntimeError("JWT_SECRET wajib diisi (minimal 32 karakter).")
    return secret


def decode_token(token: str) -> CurrentUser:
    try:
        claims = jwt.decode(
            token,
            jwt_secret(),
            algorithms=[ALGORITHM],  # daftar tetap: alg "none" dan alg lain ditolak
            issuer=ISSUER,
            options={"require": ["sub", "iat", "exp", "iss"]},
        )
        user = CurrentUser(
            id=int(claims["sub"]), username=claims["username"], role=claims["role"]
        )
    except jwt.ExpiredSignatureError:
        raise ApiError("AUTH_TOKEN_EXPIRED", headers=_CHALLENGE) from None
    except (jwt.InvalidTokenError, KeyError, ValueError, TypeError):
        # Sengaja satu kode untuk semua kerusakan token: klien tidak perlu tahu sebabnya.
        raise ApiError("AUTH_TOKEN_INVALID", headers=_CHALLENGE) from None
    if user.role not in ROLES:
        raise ApiError("AUTH_TOKEN_INVALID", headers=_CHALLENGE)
    return user


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> CurrentUser:
    """Dependency FastAPI untuk membaca dan memverifikasi Bearer token dari header."""
    if credentials is None:
        raise ApiError("AUTH_TOKEN_MISSING", headers=_CHALLENGE)
    return decode_token(credentials.credentials)


def require_role(*roles: str):
    """Dependency FastAPI: token harus valid dan perannya salah satu dari `roles`.

    Peran dicocokkan persis (admin tidak otomatis boleh melakukan yang dilakukan mahasiswa).
    """
    unknown = set(roles) - set(ROLES)
    if unknown:  # salah ketik peran ketahuan saat import, bukan saat ada yang login
        raise ValueError(f"Peran tidak dikenal: {sorted(unknown)}")

    def dependency(
        user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> CurrentUser:
        if user.role not in roles:
            raise ApiError("AUTH_FORBIDDEN_ROLE")
        return user

    return dependency
