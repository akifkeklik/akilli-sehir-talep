from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.models.refresh_token import RefreshToken


class RefreshTokenRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, token: RefreshToken) -> RefreshToken:
        self._session.add(token)
        self._session.flush()
        return token

    def get_by_hash(self, token_hash: str, *, for_update: bool = False) -> RefreshToken | None:
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        if for_update:
            # Aynı token ile eşzamanlı iki yenileme isteği sırayla işlenir (PostgreSQL; SQLite yok sayar).
            stmt = stmt.with_for_update()
        return self._session.scalars(stmt).first()

    def revoke_family(self, family_id: str, now: datetime) -> None:
        self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )

    def delete_expired_for_user(self, user_id: int, now: datetime) -> None:
        """Tablo sonsuza kadar büyümesin diye süresi dolmuş kayıtlar girişte temizlenir."""
        self._session.execute(
            delete(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.expires_at < now)
        )
