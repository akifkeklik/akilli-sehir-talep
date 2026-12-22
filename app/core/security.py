"""Parola hashleme (bcrypt) ve JWT üretme/doğrulama."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any

import bcrypt
import jwt

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError

# bcrypt en fazla 72 bayt işler; daha uzun girdiyi sessizce kesmek yerine reddederiz.
BCRYPT_MAX_BYTES = 72


def hash_password(password: str) -> str:
    raw = password.encode("utf-8")
    if len(raw) > BCRYPT_MAX_BYTES:
        raise ValueError("Parola 72 bayttan uzun olamaz.")
    salt = bcrypt.gensalt(rounds=get_settings().bcrypt_rounds)
    return bcrypt.hashpw(raw, salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    raw = password.encode("utf-8")
    if len(raw) > BCRYPT_MAX_BYTES:
        return False
    try:
        return bcrypt.checkpw(raw, password_hash.encode("utf-8"))
    except ValueError:
        return False


@lru_cache
def dummy_password_hash() -> str:
    """Olmayan kullanıcı için de hash karşılaştırması yapılır.

    Böylece "e-posta kayıtlı mı?" sorusu yanıt süresinden anlaşılamaz (timing attack).
    """
    return hash_password("zamanlama-saldirisi-onleme-parolasi")


def create_access_token(user_id: int, role: str) -> tuple[str, int]:
    settings = get_settings()
    expires_in = settings.access_token_expire_minutes * 60
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, expires_in


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],  # "none" algoritması kabul edilmez
            options={"require": ["sub", "exp", "iat"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Oturum süresi doldu, lütfen tekrar giriş yapın.") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("Geçersiz kimlik doğrulama bilgisi.") from exc
    if payload.get("type") != "access":
        raise UnauthorizedError("Geçersiz token türü.")
    return payload
