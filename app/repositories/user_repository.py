from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import UserRole
from app.models.user import User


class UserRepository:
    """Kullanıcı veri erişimi. Tüm sorgular ORM ile parametreli üretilir."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, user_id: int) -> User | None:
        return self._session.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email.strip().lower())
        return self._session.scalars(stmt).first()

    def list_staff_by_department(self, department_id: int) -> list[User]:
        stmt = select(User).where(User.role == UserRole.STAFF, User.department_id == department_id)
        return list(self._session.scalars(stmt).all())

    def first_admin(self) -> User | None:
        stmt = select(User).where(User.role == UserRole.ADMIN).order_by(User.id)
        return self._session.scalars(stmt).first()

    def add(self, user: User) -> User:
        self._session.add(user)
        self._session.flush()
        return user
