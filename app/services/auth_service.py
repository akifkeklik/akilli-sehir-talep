from __future__ import annotations

import logging
import secrets
from datetime import timedelta
from typing import NoReturn

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.metrics import AUTH_EVENTS
from app.core.security import (
    as_utc,
    create_access_token,
    dummy_password_hash,
    hash_password,
    hash_token,
    new_refresh_token,
    verify_password,
)
from app.db.base import utcnow
from app.models.enums import UserRole
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.repositories.refresh_token_repository import RefreshTokenRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import RegisterRequest, TokenResponse, UserOut

INVALID_CREDENTIALS = "E-posta veya parola hatalı."
INVALID_REFRESH = "Oturum geçersiz, lütfen tekrar giriş yapın."

logger = logging.getLogger(__name__)


class AuthService:
    def __init__(self, session: Session, users: UserRepository, refresh_tokens: RefreshTokenRepository) -> None:
        self._session = session
        self._users = users
        self._refresh_tokens = refresh_tokens

    def register(self, data: RegisterRequest) -> User:
        """Sadece vatandaş kaydı. Rol istemciden alınmaz; her zaman CITIZEN atanır."""
        if self._users.get_by_email(data.email) is not None:
            raise ConflictError("Bu e-posta adresiyle kayıtlı bir hesap zaten var.")
        user = User(
            full_name=data.full_name,
            email=data.email.lower(),
            password_hash=hash_password(data.password),
            role=UserRole.CITIZEN,
        )
        try:
            self._users.add(user)
            self._session.commit()
        except IntegrityError as exc:  # eşzamanlı aynı e-posta ile kayıt
            self._session.rollback()
            raise ConflictError("Bu e-posta adresiyle kayıtlı bir hesap zaten var.") from exc
        return user

    def login(self, email: str, password: str) -> TokenResponse:
        user = self._users.get_by_email(email)
        if user is None:
            verify_password(password, dummy_password_hash())  # sabit süreli yanıt
            self._login_failed()
        elif not verify_password(password, user.password_hash):
            self._login_failed()
        self._refresh_tokens.delete_expired_for_user(user.id, utcnow())
        response = self._issue_tokens(user, family_id=secrets.token_hex(16))
        self._session.commit()
        AUTH_EVENTS.labels(event="login_success").inc()
        logger.info("Giriş başarılı", extra={"user_id": user.id, "role": user.role.value})
        return response

    def refresh(self, raw_token: str) -> TokenResponse:
        """Refresh token rotation: eski token iptal edilir, yeni access + refresh token verilir."""
        record = self._refresh_tokens.get_by_hash(hash_token(raw_token), for_update=True)
        if record is None:
            raise UnauthorizedError(INVALID_REFRESH)
        now = utcnow()
        if record.revoked_at is not None:
            # Daha önce kullanılmış bir token tekrar geldi: ya saldırgan ya da gerçek kullanıcı
            # çalınmış bir kopyayı kullanıyor. Hangisi olduğunu bilemeyiz; zinciri toptan kapatırız.
            self._refresh_tokens.revoke_family(record.family_id, now)
            self._session.commit()
            AUTH_EVENTS.labels(event="refresh_reuse_detected").inc()
            logger.warning(
                "Refresh token tekrar kullanıldı; oturum zinciri iptal edildi",
                extra={"user_id": record.user_id, "family_id": record.family_id},
            )
            raise UnauthorizedError("Güvenlik nedeniyle oturum sonlandırıldı, lütfen tekrar giriş yapın.")
        if as_utc(record.expires_at) <= now:
            raise UnauthorizedError("Oturum süresi doldu, lütfen tekrar giriş yapın.")
        user = self._users.get_by_id(record.user_id)
        if user is None:
            raise UnauthorizedError(INVALID_REFRESH)

        record.revoked_at = now
        response = self._issue_tokens(user, family_id=record.family_id)
        self._session.commit()
        AUTH_EVENTS.labels(event="refresh").inc()
        return response

    def logout(self, raw_token: str) -> None:
        """Oturum zincirini kapatır. Token bilinmese de hata vermez (idempotent)."""
        record = self._refresh_tokens.get_by_hash(hash_token(raw_token))
        if record is not None:
            self._refresh_tokens.revoke_family(record.family_id, utcnow())
            self._session.commit()
            AUTH_EVENTS.labels(event="logout").inc()

    def _issue_tokens(self, user: User, *, family_id: str) -> TokenResponse:
        settings = get_settings()
        access_token, expires_in = create_access_token(user.id, user.role.value)
        raw_refresh = new_refresh_token()
        refresh_seconds = settings.refresh_token_expire_days * 24 * 3600
        self._refresh_tokens.add(
            RefreshToken(
                user_id=user.id,
                token_hash=hash_token(raw_refresh),
                family_id=family_id,
                expires_at=utcnow() + timedelta(seconds=refresh_seconds),
            )
        )
        return TokenResponse(
            access_token=access_token,
            expires_in=expires_in,
            refresh_token=raw_refresh,
            refresh_expires_in=refresh_seconds,
            user=UserOut.model_validate(user),
        )

    @staticmethod
    def _login_failed() -> NoReturn:
        AUTH_EVENTS.labels(event="login_failed").inc()
        raise UnauthorizedError(INVALID_CREDENTIALS)
