"""Endpoint login untuk mahasiswa UNSRAT dan admin kantin."""

import time
from typing import Annotated

import jwt
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.errors import ApiError
from app.models import User
from app.passwords import dummy_hash, verify_password
from app.security import ALGORITHM, ISSUER, jwt_secret

TOKEN_TTL_SECONDS = 60 * 60  # token JWT berlaku selama 60 menit

router = APIRouter(prefix="/v1/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Annotated[Session, Depends(get_session)]) -> TokenResponse:
    """Periksa username dan password, lalu terbitkan token JWT HS256."""
    user = db.scalar(select(User).where(User.username == body.username))

    # Baik username tidak ditemukan maupun password salah harus sama-sama menjalankan bcrypt
    # dan menjawab error yang persis sama agar daftar akun tidak bisa ditebak.
    hash_tersimpan = user.password_hash if user else dummy_hash()
    password_cocok = verify_password(body.password, hash_tersimpan)
    if user is None or not password_cocok:
        raise ApiError("AUTH_INVALID_CREDENTIALS")

    sekarang = int(time.time())
    klaim = {
        "sub": str(user.id),  # standar JWT: subject berupa string
        "username": user.username,
        "role": user.role,
        "iat": sekarang,
        "exp": sekarang + TOKEN_TTL_SECONDS,
        "iss": ISSUER,
    }
    token = jwt.encode(klaim, jwt_secret(), algorithm=ALGORITHM)
    return TokenResponse(access_token=token, expires_in=TOKEN_TTL_SECONDS)
