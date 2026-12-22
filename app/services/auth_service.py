from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import create_access_token, dummy_password_hash, hash_password, verify_password
from app.models.enums import UserRole
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import RegisterRequest, TokenResponse, UserOut

INVALID_CREDENTIALS = "E-posta veya parola hatalı."


class AuthService:
    def __init__(self, session: Session, users: UserRepository) -> None:
        self._session = session
        self._users = users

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
            raise UnauthorizedError(INVALID_CREDENTIALS)
        if not verify_password(password, user.password_hash):
            raise UnauthorizedError(INVALID_CREDENTIALS)
        token, expires_in = create_access_token(user.id, user.role.value)
        return TokenResponse(access_token=token, expires_in=expires_in, user=UserOut.model_validate(user))
